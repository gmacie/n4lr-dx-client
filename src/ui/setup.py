"""Dialogs: first-run setup, and LoTW sync.

The work itself lives in services/; these only collect input, run it off
the UI thread and show progress.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

import flet as ft

from engine import Account, Logbook
from engine.geo import grid_to_latlon
from engine import fills as fills_mod
from services import clusters, credentials, lotw_files
from services.lotw import DxccAccountChoice, LotwCancelled, LotwError, sync_logbook
from services.settings import Settings

log = logging.getLogger(__name__)

CALL_RE_HINT = "e.g. N4LR"


def _valid_grid(g: str) -> bool:
    try:
        grid_to_latlon(g)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------- first run


def first_run_dialog(page: ft.Page, settings: Settings, on_done: Callable[[], Awaitable[None]]) -> ft.AlertDialog:
    """Callsign, grid, cluster server (and its password, your name and QTH, if
    you like). Saves settings and calls on_done()."""
    f_call = ft.TextField(label="Your callsign", hint_text=CALL_RE_HINT, width=220, autofocus=True,
                          capitalization=ft.TextCapitalization.CHARACTERS)
    f_ssid = ft.TextField(label="SSID (optional)", hint_text="e.g. 22 for N4LR-22", width=220)
    f_grid = ft.TextField(label="Grid (4 or 6 chars)", hint_text="e.g. EM50 or EM50xk", width=220,
                          capitalization=ft.TextCapitalization.CHARACTERS)
    default = clusters.by_node(clusters.DEFAULT_NODE)
    f_server = ft.Dropdown(label="Cluster server", width=460, menu_height=360, enable_filter=True, editable=True,
                           value=default.node if default else None,
                           options=[ft.DropdownOption(key=x.node, text=x.label) for x in clusters.servers()])
    f_pw = ft.TextField(label="Cluster password (optional)", password=True, can_reveal_password=True, width=220,
                        tooltip="Only if your cluster node asks for one. Kept in your system's password store, not in a file.")
    f_name = ft.TextField(label="Name (optional)", hint_text="e.g. Gordy", width=220)
    f_qth = ft.TextField(label="QTH (optional)", hint_text="Town, State", width=220)
    err = ft.Text("", color=ft.Colors.ERROR)

    async def save(e):
        call = (f_call.value or "").strip().upper().split("-")[0]
        ssid = (f_ssid.value or "").strip()
        grid = (f_grid.value or "").strip().upper()
        if not call or not any(ch.isdigit() for ch in call):
            err.value = "Enter your callsign"
        elif ssid and not ssid.isdigit():
            err.value = "SSID is a number, e.g. 22"
        elif not _valid_grid(grid):
            err.value = "Enter a 4 or 6 character grid, e.g. EM50"
        elif not f_server.value or not clusters.by_node(f_server.value):
            err.value = "Pick a cluster server"
        else:
            srv = clusters.by_node(f_server.value)
            settings.callsign = f"{call}-{ssid}" if ssid else call
            settings.cluster_host, settings.cluster_port = srv.host, srv.port
            settings.cluster_software = srv.software or "cc"
            settings.station_name = " ".join((f_name.value or "").split())
            settings.station_qth = " ".join((f_qth.value or "").split())
            if f_pw.value:
                credentials.save_cluster_password(f_pw.value)
            settings.add_account(Account.simple(call, grid[:4]), make_default=True)
            settings.my_grid = grid if len(grid) == 6 else ""
            page.pop_dialog()
            await on_done()
            return
        page.update()

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text("Welcome to LRspots"),
        content=ft.Column([
            ft.Text("Three things to get started (the rest are optional). You can change them all later "
                    "in Settings."),
            ft.Row([f_call, f_ssid]), ft.Row([f_grid, f_pw]), f_server,
            ft.Row([f_name, f_qth]),
            ft.Text("The grid is used for bearings, distances, sunrise/sunset, and your VUCC/FFMA account. "
                    "The password is only for nodes that ask for one. Name and QTH are sent to the node "
                    "at login, for its user list.", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            err,
        ], tight=True, spacing=12, width=480),
        actions=[ft.Button(content=ft.Text("Start"), on_click=save)],
    )
    return dlg


# ---------------------------------------------------------------- LoTW sync


class SyncJob:
    """The LoTW sync, which keeps running after its dialog is closed.
    `message` is the latest progress line; listeners (the open dialog, the
    status bar) are told about each one."""

    def __init__(self):
        self.running = False
        self.cancel = False  # Cancel pressed: the worker's next progress line stops it
        self.message = ""
        self.listeners: list[Callable[[str, bool], None]] = []

    def tell(self, msg: str) -> None:
        self.message = msg
        for fn in list(self.listeners):
            try:
                fn(msg, self.running)
            except Exception:  # a closed dialog etc.
                pass


JOB = SyncJob()


def lotw_sync_dialog(page: ft.Page, settings: Settings, logbook_path, current: Logbook | None,
                     on_synced: Callable[[Logbook], None],
                     on_fills: Callable[[list], None] | None = None) -> ft.AlertDialog:
    """Asks for the LoTW login if it isn't saved and starts the sync. The sync
    runs in the background: the dialog can be closed, progress shows in the
    status bar, and the logbook is saved after each stage."""
    saved_user, saved_pw = credentials.load()
    f_user = ft.TextField(label="LoTW username", value=saved_user or "", width=260)
    f_pw = ft.TextField(label="LoTW password", value=saved_pw or "", password=True, can_reveal_password=True,
                        width=260)
    f_remember = ft.Checkbox(label="Remember login (Windows Credential Manager)", value=True)
    f_full = ft.Checkbox(label="Full download (slower; use if numbers look wrong)", value=current is None,
                         disabled=current is None)
    f_qsos = ft.Checkbox(label="Also download all QSOs (slow)", value=bool(settings.lotw_all_qsos),
                         tooltip="Your unconfirmed QSOs too. Only used to tell a \"New DXCC (never worked)\"\n"
                                 "spot from an \"Unconfirmed DXCC\" one. For a big log this adds a long\n"
                                 "download and changes very little.")
    f_acct = ft.Dropdown(label="DXCC award account", visible=False, width=360)
    status = ft.Text("", selectable=True, expand=True)  # wraps: the Done line can list new confirmations
    ring = ft.ProgressRing(width=18, height=18, visible=False)
    start_btn = ft.Button(content=ft.Text("Sync now"))

    def cancel(e=None):
        if JOB.running and not JOB.cancel:
            JOB.cancel = True
            JOB.tell("Cancelling... (stops within a second while LoTW is busy; a download in progress "
                     "stops when LoTW next sends something)")

    cancel_btn = ft.TextButton(content=ft.Text("Cancel sync"), icon=ft.Icons.STOP_CIRCLE_OUTLINED,
                               on_click=cancel, visible=JOB.running,
                               tooltip="Stop the sync. What's already downloaded is kept; Sync now carries on from there.")

    def close(e=None):
        if show_progress in JOB.listeners:
            JOB.listeners.remove(show_progress)
        page.pop_dialog()

    close_btn = ft.TextButton(content=ft.Text("Close"), on_click=close)
    note = ft.Text("Step 1 is your DXCC credits (seconds). Step 2 is your confirmations: the first time, "
                   "LoTW can take over an hour to build that report for a big log; later syncs only fetch "
                   "what's new. You can close this window: the sync carries on, with a marker in the status bar.",
                   size=12, color=ft.Colors.ON_SURFACE_VARIANT)

    def show_progress(msg: str, running: bool) -> None:
        status.value = msg
        ring.visible = running
        start_btn.disabled = running
        cancel_btn.visible = running
        close_btn.content = ft.Text("Run in background" if running else "Close")
        page.update()

    JOB.listeners.append(show_progress)
    if JOB.running:  # reopened while a sync is going
        status.value, ring.visible, start_btn.disabled = JOB.message, True, True
        close_btn.content = ft.Text("Run in background")

    base_call = settings.base_call

    async def run(e):
        user, pw = (f_user.value or "").strip(), f_pw.value or ""
        if not user or not pw:
            status.value = "Enter your LoTW username and password."
            page.update()
            return
        if JOB.running:
            return
        if f_remember.value:
            credentials.save(user, pw)
        if bool(f_qsos.value) != bool(settings.lotw_all_qsos):
            settings.lotw_all_qsos = bool(f_qsos.value)
            settings.save(logbook_path.with_name("settings.json"))
        JOB.running, JOB.cancel = True, False
        JOB.tell("Starting...")

        loop = asyncio.get_running_loop()

        def progress(msg: str):  # called from the worker thread
            if JOB.cancel:
                raise LotwCancelled("cancelled")
            loop.call_soon_threadsafe(JOB.tell, msg)

        if f_full.value or current is None:
            lb = Logbook(account=settings.get_default_account())
            lb.was_place = settings.was_place or None
            lb.states_version = 2  # this download brings the states with their places
            lb.dxcc_account_id = current.dxcc_account_id if current else None
            if current is not None:  # keep what your ADIF import added (worked is still worked)
                lb.worked_dxcc |= current.worked_dxcc
                lb.worked_band |= current.worked_band
                lb.worked_mode |= current.worked_mode
                lb.paper_dxcc |= current.paper_dxcc
                lb.paper_band |= current.paper_band
                lb.paper_mode |= current.paper_mode
                lb.state_paper |= current.state_paper  # WAS paper cards and worked states from your ADIF
                lb.state_worked |= current.state_worked
                for src, dst in ((current.marathon_dxcc, lb.marathon_dxcc), (current.marathon_zones, lb.marathon_zones),
                                 (current.marathon_band_dxcc, lb.marathon_band_dxcc),
                                 (current.marathon_band_zones, lb.marathon_band_zones)):
                    for y, v in src.items():  # the Marathon counts worked, ADIF imports included
                        dst[y] |= v
                for loc, bands in current.paper_grids_by_loc.items():
                    for band, grids in bands.items():
                        lb.paper_grids_by_loc[loc][band] |= grids
                for loc, bands in current.paper_grid_credit.items():
                    for band, credits in bands.items():
                        lb.paper_grid_credit[loc][band].update(credits)
                for loc, bands in current.grids_worked_by_loc.items():  # worked grids from your ADIF
                    for band, grids in bands.items():
                        lb.grids_worked_by_loc[loc][band] |= grids
                lb.touch()
                lb.adif_import = current.adif_import
        else:
            lb = Logbook.load(logbook_path) if logbook_path.exists() else Logbook()
            lb.account = settings.get_default_account()
            lb.was_place = settings.was_place or None
        # what's confirmed before, to tell what this sync adds (not on the very first sync: all of it)
        # (from the saved logbook, not `current`: a second sync from the same dialog must not repeat them)
        try:
            before = None
            if logbook_path.exists():
                old = Logbook.load(logbook_path)
                old.account = settings.get_default_account()  # the same grids as after the sync
                old.was_place = settings.was_place or None
                before = fills_mod.snapshot(old)
        except Exception:  # noqa: BLE001 (an unreadable logbook: no list this time)
            before = None
        data = logbook_path.parent
        downloads: list[tuple[str, str]] = []

        def on_download(kind: str, text: str):  # worker thread: keep the file as LoTW sent it
            downloads.append((kind, text))
            lotw_files.save_download(data, kind, text)
            if kind == "confirmations":
                n = lotw_files.merge_confirmations(data, text)
                log.info("LoTW: %s now has %d confirmations", lotw_files.MERGED, n)

        def report_fills() -> list:
            if before is None or not downloads:
                return []
            try:
                found = fills_mod.new_fills(before, lb, downloads, synced=lb.last_sync or "")
                if found:
                    lotw_files.add_fills(data, found)
                for f in found:
                    log.info("LoTW new confirmation: %s", f.line())
                if on_fills:
                    on_fills(found)
                return found
            except Exception:  # noqa: BLE001 (the sync itself went fine)
                log.exception("LoTW: couldn't work out the new confirmations")
                return []

        acct_id = int(f_acct.value) if f_acct.visible and f_acct.value else None
        all_qsos = bool(f_qsos.value)
        stage_names = {"credits": "DXCC credits", "qsls": "confirmations", "qsos": "QSOs"}
        next_step = {"credits": "step 2, your confirmations", "qsls": "step 3, all your QSOs (slow for a big log)"}

        def on_stage(name: str):  # worker thread: save, then hand the app a fresh copy
            lb.save(logbook_path)
            copy = Logbook.load(logbook_path)
            loop.call_soon_threadsafe(on_synced, copy)
            if name == "credits" or (name == "qsls" and all_qsos):
                progress(f"Saved {stage_names[name]}. Next: {next_step[name]}...")

        try:
            counts = await asyncio.to_thread(
                sync_logbook, lb, user, pw, owncall=base_call, progress=progress,
                save_credits_to=logbook_path.with_name("dxcc_credits.adi"), dxcc_account_id=acct_id,
                on_stage=on_stage, include_qsos=all_qsos, on_download=on_download)
            st = lb.stats()
            found = report_fills()
            JOB.running = False
            filled = ""
            if found:
                shown = "; ".join(f"{f.call or '?'} {f.band} ({', '.join(f.filled)})" for f in found[:4])
                filled = f" New: {shown}{f' and {len(found) - 4} more' if len(found) > 4 else ''}."
            done = (f"Done: {counts['qsls']} new confirmations. "
                    f"DXCC {st['dxcc_confirmed']}/{st['dxcc_total']}, Challenge {st['challenge_slots']}, "
                    f"FFMA {st['ffma_confirmed']}/{st['ffma_total']}.{filled}")
            log.info("LoTW sync %s", done)
            JOB.tell(done)
        except DxccAccountChoice as choice:
            f_acct.options = [ft.DropdownOption(key=str(a.id), text=f"{a.id}: {a.callsign} ({a.entity_name})")
                              for a in choice.accounts]
            f_acct.value = str(choice.accounts[0].id)
            f_acct.visible = True
            JOB.running = False
            JOB.tell("Your LoTW login has more than one DXCC award account. Pick one and sync again.")
        except LotwCancelled:
            log.info("LoTW sync cancelled")
            report_fills()
            JOB.running, JOB.cancel = False, False
            JOB.tell("Sync cancelled. What was downloaded is saved; Sync now carries on from there.")
        except LotwError as err:
            log.warning("LoTW sync stopped: %s", err)
            report_fills()  # what it got before it stopped is saved, so say what that filled
            JOB.running = False
            JOB.tell(f"LoTW: {err}. What was downloaded is saved; Sync again carries on from there.")
        except Exception as err:  # never leave the job stuck as running
            log.exception("LoTW sync failed")
            JOB.running = False
            JOB.tell(f"LoTW sync failed: {err}")

    start_btn.on_click = run
    return ft.AlertDialog(
        modal=True,
        title=ft.Text("Sync with LoTW"),
        content=ft.Column([
            ft.Text(f"Downloads your DXCC credits and LoTW confirmations for {base_call or 'your callsign'}."),
            f_user, f_pw, f_remember, f_full, f_qsos, f_acct,
            ft.Row([ring, status], vertical_alignment=ft.CrossAxisAlignment.CENTER),
            note,
        ], tight=True, spacing=10, width=480),
        actions=[cancel_btn, close_btn, start_btn],
    )
