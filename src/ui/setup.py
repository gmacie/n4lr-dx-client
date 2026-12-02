"""Dialogs: first-run setup, and LoTW sync.

The work itself lives in services/; these only collect input, run it off
the UI thread and show progress.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

import flet as ft

from engine import Account, Logbook
from engine.geo import grid_to_latlon
from services import clusters, credentials
from services.lotw import DxccAccountChoice, LotwError, sync_logbook
from services.settings import Settings

CALL_RE_HINT = "e.g. N4LR"


def _valid_grid(g: str) -> bool:
    try:
        grid_to_latlon(g)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------- first run


def first_run_dialog(page: ft.Page, settings: Settings, on_done: Callable[[], Awaitable[None]]) -> ft.AlertDialog:
    """Callsign, grid, cluster server. Saves settings and calls on_done()."""
    f_call = ft.TextField(label="Your callsign", hint_text=CALL_RE_HINT, width=220, autofocus=True,
                          capitalization=ft.TextCapitalization.CHARACTERS)
    f_ssid = ft.TextField(label="SSID (optional)", hint_text="e.g. 22 for N4LR-22", width=220)
    f_grid = ft.TextField(label="Grid (4 or 6 chars)", hint_text="e.g. EM50 or EM50xk", width=220,
                          capitalization=ft.TextCapitalization.CHARACTERS)
    default = clusters.by_node(clusters.DEFAULT_NODE)
    f_server = ft.Dropdown(label="Cluster server", width=460, menu_height=360, enable_filter=True, editable=True,
                           value=default.node if default else None,
                           options=[ft.DropdownOption(key=x.node, text=x.label) for x in clusters.servers()])
    err = ft.Text("", color=ft.Colors.RED_300)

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
            settings.add_account(Account.simple(call, grid[:4]), make_default=True)
            settings.my_grid = grid if len(grid) == 6 else ""
            page.pop_dialog()
            await on_done()
            return
        page.update()

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text("Welcome to N4LR DX Client"),
        content=ft.Column([
            ft.Text("Three things to get started. You can change them later in Settings."),
            ft.Row([f_call, f_ssid]), f_grid, f_server,
            ft.Text("The grid is used for bearings, distances, sunrise/sunset, and your VUCC/FFMA account.",
                    size=12, color=ft.Colors.GREY_400),
            err,
        ], tight=True, spacing=12, width=480),
        actions=[ft.Button(content=ft.Text("Start"), on_click=save)],
    )
    return dlg


# ---------------------------------------------------------------- LoTW sync


def lotw_sync_dialog(page: ft.Page, settings: Settings, logbook_path, current: Logbook | None,
                     on_synced: Callable[[Logbook], None]) -> ft.AlertDialog:
    """Asks for the LoTW login if it isn't saved, runs the sync, reports progress."""
    saved_user, saved_pw = credentials.load()
    f_user = ft.TextField(label="LoTW username", value=saved_user or "", width=260)
    f_pw = ft.TextField(label="LoTW password", value=saved_pw or "", password=True, can_reveal_password=True,
                        width=260)
    f_remember = ft.Checkbox(label="Remember login (Windows Credential Manager)", value=True)
    f_full = ft.Checkbox(label="Full download (slower; use if numbers look wrong)", value=current is None,
                         disabled=current is None)
    f_acct = ft.Dropdown(label="DXCC award account", visible=False, width=360)
    status = ft.Text("", selectable=True)
    ring = ft.ProgressRing(width=18, height=18, visible=False)
    start_btn = ft.Button(content=ft.Text("Sync now"))
    close_btn = ft.TextButton(content=ft.Text("Close"), on_click=lambda e: page.pop_dialog())

    base_call = settings.base_call

    async def run(e):
        user, pw = (f_user.value or "").strip(), f_pw.value or ""
        if not user or not pw:
            status.value = "Enter your LoTW username and password."
            page.update()
            return
        if f_remember.value:
            credentials.save(user, pw)
        start_btn.disabled = close_btn.disabled = True
        ring.visible = True
        status.value = "Starting..."
        page.update()

        loop = asyncio.get_running_loop()

        def progress(msg: str):  # called from the worker thread
            def show():
                status.value = msg
                page.update()

            loop.call_soon_threadsafe(show)

        if f_full.value or current is None:
            lb = Logbook(account=settings.get_default_account())
            lb.dxcc_account_id = current.dxcc_account_id if current else None
        else:
            lb = Logbook.load(logbook_path) if logbook_path.exists() else Logbook()
            lb.account = settings.get_default_account()
        acct_id = int(f_acct.value) if f_acct.visible and f_acct.value else None
        try:
            counts = await asyncio.to_thread(
                sync_logbook, lb, user, pw, owncall=base_call, progress=progress,
                save_credits_to=logbook_path.with_name("dxcc_credits.adi"), dxcc_account_id=acct_id)
            await asyncio.to_thread(lb.save, logbook_path)
            st = lb.stats()
            status.value = (f"Done: {counts['qsls']} new confirmations. "
                            f"DXCC {st['dxcc_confirmed']}/{st['dxcc_total']}, Challenge {st['challenge_slots']}, "
                            f"FFMA {st['ffma_confirmed']}/{st['ffma_total']}.")
            on_synced(lb)
        except DxccAccountChoice as choice:
            f_acct.options = [ft.DropdownOption(key=str(a.id), text=f"{a.id}: {a.callsign} ({a.entity_name})")
                              for a in choice.accounts]
            f_acct.value = str(choice.accounts[0].id)
            f_acct.visible = True
            status.value = "Your LoTW login has more than one DXCC award account. Pick one and sync again."
        except LotwError as err:
            status.value = f"LoTW: {err}"
        finally:
            start_btn.disabled = close_btn.disabled = False
            ring.visible = False
            page.update()

    start_btn.on_click = run
    return ft.AlertDialog(
        modal=True,
        title=ft.Text("Sync with LoTW"),
        content=ft.Column([
            ft.Text(f"Downloads your DXCC credits, QSOs and QSLs for {base_call or 'your callsign'}."),
            f_user, f_pw, f_remember, f_full, f_acct,
            ft.Row([ring, status], vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], tight=True, spacing=10, width=480),
        actions=[close_btn, start_btn],
    )
