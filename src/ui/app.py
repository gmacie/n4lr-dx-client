"""The window: status bar, tabs, and the background tasks (cluster, refresh)."""

from __future__ import annotations

import asyncio
from pathlib import Path
import logging
import os
import sys
from collections import deque
from datetime import datetime, timezone

import flet as ft

from services import settings as settings_mod

from app.history import History
from app.controller import Controller
from app.runtime import load_runtime
from engine import CtyDat, NeedsProvider
from engine import logbook as logbook_mod
from engine.logbook import Logbook, skip_line
from services import backup as backup_mod
from services import userfiles as userfiles_mod
from services import cluster_log as cluster_log_mod
from services import clusters, credentials, cty_update, lotw_files, notify, solar, speech, updates, wwv
from app.dialects import Station, dialect_for
from services.cluster import ClusterClient, ClusterConfig
from services.sun import countdown

from app import alerts, entity_search
from app import whats_new
from app import band_colors as band_colors_mod
from app import dxbm
from app import columns as columns_mod
from app.controller import ALL_BANDS, alert_label
from app.starter_triggers import apply_switches
from engine import default_list

from app.blocklist import BlockList

from .alerts_tab import AlertsTab
from .block_tab import BlockTab
from .help_tab import HelpTab
from .history_tab import HistoryTab
from .challenge import ChallengeView
from .dxcc_tab import DxccView
from .marathon_tab import MarathonView
from .states_tab import StatesView
from .grids import GridAwardView, ffma_view, vucc_view
from .command_bar import CommandBar
from .node_tab import NodeSettings
from .notify_tab import NotifyTab
from .whats_new_dialog import whats_new_dialog
from .fills_dialog import fills_dialog
from .live_spots import COLUMNS, LiveSpots
from .setup import JOB as LOTW_JOB
from .setup import first_run_dialog, lotw_sync_dialog
from .watch_tab import WatchTab
from .wwv_tab import WwvTab

log = logging.getLogger(__name__)
APP_VERSION = "0.9.34"
IS_BETA = True  # shows BETA beside your callsign on Live Spots; False for the first full release
REFRESH_S = 0.5


async def offer_previous_copy(page: ft.Page) -> None:
    """A new version unzipped into a new folder starts with an empty data
    folder. If earlier copies of the app beside it have settings, offer to
    copy one over; with several, the user picks which (newest is ticked).
    Never automatic, so a fresh copy can start fresh."""
    import os  # noqa: PLC0415
    from datetime import datetime  # noqa: PLC0415

    data = settings_mod.data_dir()
    found = backup_mod.find_previous_all(data)
    if not found:
        return
    done: asyncio.Future = asyncio.get_running_loop().create_future()

    def used(d) -> str:
        try:
            return datetime.fromtimestamp(os.path.getmtime(d / "settings.json")).strftime("%Y-%m-%d %H:%M")
        except OSError:
            return "?"

    pick = ft.RadioGroup(value=str(found[0]), content=ft.Column([
        ft.Radio(value=str(d), label=f"{d.parent}   (last used {used(d)})") for d in found[:10]], spacing=0))

    def choose(do_copy: bool):
        page.pop_dialog()
        if do_copy:
            old = next((d for d in found if str(d) == pick.value), found[0])
            copied = backup_mod.copy_previous(old, data)
            log.info("copied %s from %s", ", ".join(copied), old)
        if not done.done():
            done.set_result(None)

    if len(found) == 1:
        where = [ft.Text("This copy of the app has no settings yet. An earlier copy beside it has:"),
                 ft.Text(str(found[0].parent), font_family="Consolas", size=12, selectable=True)]
    else:
        where = [ft.Text(f"This copy of the app has no settings yet. {len(found)} earlier copies beside it have "
                         "settings; pick the one to copy from (the most recently used is ticked):"), pick]
    page.show_dialog(ft.AlertDialog(
        modal=True,
        title=ft.Text("Settings from your previous version"),
        content=ft.Column(where + [
            ft.Text("Copy its settings, alarms, watch list, block list and LoTW log into this copy? "
                    "(The earlier copy is left as it is.)"),
        ], tight=True, spacing=8, width=620),
        actions=[ft.TextButton(content=ft.Text("Start fresh"), on_click=lambda e: choose(False)),
                 ft.Button(content=ft.Text("Copy my settings"), on_click=lambda e: choose(True))],
    ))
    await done


async def main(page: ft.Page):
    page.title = f"LRspots {APP_VERSION}"
    # Colours in the app are theme roles (PRIMARY, TERTIARY, ...), defined here for
    # dark and light, so switching the theme in Settings recolours everything.
    page.theme = ft.Theme(color_scheme=ft.ColorScheme(
        primary="#1565C0", secondary="#2E7D32", tertiary="#A15C00", error="#C62828",
        on_surface_variant="#5F6368", outline="#757575"))
    page.dark_theme = ft.Theme(color_scheme=ft.ColorScheme(
        primary="#90CAF9", secondary="#81C784", tertiary="#FFD54F", error="#E57373",
        on_surface_variant="#BDBDBD", outline="#9E9E9E"))
    page.theme_mode = ft.ThemeMode.DARK
    page.window.width = 1400
    page.window.height = 900
    assets = Path(__file__).resolve().parent.parent / "assets"
    ico = assets / ("icon_windows.ico" if sys.platform == "win32" else "icon.png")
    if ico.exists():  # the window's icon (a built Windows app also has it in its .exe)
        page.window.icon = str(ico)

    await offer_previous_copy(page)
    rt = await asyncio.to_thread(load_runtime)

    def zone_of(call: str):  # DX Marathon zones for unconfirmed QSOs (LoTW has no CQZ for them)
        hit = rt.cty.lookup(call) if rt.cty is not None else None
        return hit.cq if hit else None
    logbook_mod.ZONE_OF = zone_of
    page.theme_mode = ft.ThemeMode.LIGHT if rt.settings.theme == "light" else ft.ThemeMode.DARK
    rt.triggers = alerts.order(apply_switches(rt.triggers, rt.settings.show_ffma, rt.settings.show_vucc,
                                              rt.settings.show_dxcc, rt.settings.show_states,
                                              rt.settings.show_marathon, rt.settings.marathon_challenge))
    rt.save_triggers(rt.triggers)
    history = History(rt.folder / "history")  # spots of calls you track (Watch / alarm History ticks)
    ctl = Controller(rt.triggers, rt.cty, rt.needs, rt.lotw_users, home_grid=rt.settings.home_grid(),
                     keep_minutes=rt.settings.spot_minutes or 20, history=history)
    ctl.set_my_call(rt.settings.callsign)  # your continent: pinned lines keep a spot heard there
    client: ClusterClient | None = None
    cluster_log: deque[str] = deque(maxlen=1000)
    session_file = cluster_log_mod.ClusterLogFile(rt.folder / "cluster.log")

    # ---------------------------------------------------------------- status bar
    conn = ft.Text("Cluster: not connected", color=ft.Colors.ERROR, weight=ft.FontWeight.BOLD,
                   no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS, expand=3)
    rate = ft.Text("Rate: 0/min", color=ft.Colors.SECONDARY, weight=ft.FontWeight.BOLD)
    utc = ft.Text("", color=ft.Colors.PRIMARY, weight=ft.FontWeight.BOLD)
    lotw_note = ft.Text("", color=ft.Colors.ON_SURFACE_VARIANT, size=12,
                        no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS, expand=2,
                        text_align=ft.TextAlign.RIGHT)

    # sunrise / sunset at your grid, and solar numbers
    sunrise_t = ft.Text("--:--")
    sunset_t = ft.Text("--:--")
    sun_note = ft.Text("", color=ft.Colors.SECONDARY, weight=ft.FontWeight.BOLD)
    sun_box = ft.Row([ft.Icon(ft.Icons.WB_SUNNY, color=ft.Colors.AMBER, size=20), sunrise_t,
                      ft.Icon(ft.Icons.NIGHTLIGHT_ROUND, color=ft.Colors.INDIGO_200, size=20), sunset_t,
                      sun_note], spacing=6, visible=False)
    solar_t = ft.Text("SFI:— A:— K:—", color=ft.Colors.TERTIARY, weight=ft.FontWeight.BOLD)

    def update_sun() -> None:
        home_grid = rt.settings.home_grid()
        sun_box.visible = bool(home_grid)
        if not home_grid:
            return
        try:
            times, note = countdown(home_grid, datetime.now().astimezone())
        except ValueError:
            sun_box.visible = False
            return
        sun_box.tooltip = f"At {home_grid} (local time)"
        sunrise_t.value = times.sunrise.strftime("%H:%M")
        sunset_t.value = times.sunset.strftime("%H:%M")
        sun_note.value = f"({note})"

    # A small marker only while a LoTW sync runs (or if it failed); the
    # progress text itself stays in the LoTW dialog, never in this bar.
    sync_ring = ft.ProgressRing(width=14, height=14, stroke_width=2)
    sync_err = ft.Icon(ft.Icons.SYNC_PROBLEM, size=16, color=ft.Colors.ERROR, visible=False)
    sync_box = ft.Container(ft.Row([sync_ring, sync_err, ft.Text("LoTW", size=13)], spacing=6, tight=True),
                            visible=False, tooltip="LoTW sync: click to open", on_click=lambda e: open_lotw())
    # On a narrow screen the cluster name and the LoTW users note shrink
    # (with "..."); sunrise/sunset, SFI, UTC and the version always fit.
    status_bar = ft.Row([conn, ft.Container(width=20), rate, ft.Container(width=20), sync_box,
                         lotw_note,
                         ft.Container(width=20), sun_box, ft.Container(width=20), solar_t,
                         ft.Container(width=20), utc, ft.Container(width=16),
                         ft.Text(f"v{APP_VERSION}", size=12, color=ft.Colors.OUTLINE,
                                 tooltip=f"LRspots {APP_VERSION}, the N4LR DX Client")],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER)

    settings_note = ft.Text("")  # under Settings > Save

    def set_status(msg: str) -> None:
        ok = msg.startswith("Connected")
        conn.value = conn.tooltip = f"Cluster: {msg}"
        if ok and settings_note.value == "Saved. Reconnecting...":
            settings_note.value = "Saved. Connected."
        if ok and client is not None and client.software and client.software != s.cluster_software:
            s.cluster_software = client.software  # the node's welcome text named its software
            s.save(rt.folder / "settings.json")
        if ok and client is not None:
            apply_software(client.software)
        d = dialect_for(client.software) if ok and client is not None else None
        if d is not None and d.band_filter:
            # CC Cluster: read the node's band settings once logged in, so the band lists match it
            # (other software has no DXBM or BANDTIME filter: AR-Cluster reads them as a callsign)
            ask = d.ask_bands()
            asyncio.get_running_loop().call_later(3, lambda: client is not None and send_command(ask))
            if d.time_filter:
                asyncio.get_running_loop().call_later(4, lambda: client is not None and node_settings.ask_times())
        elif d is not None:
            # not CC Cluster: a CC node's saved band settings don't apply here, so show every band
            live.set_node_off(set())
            watch_tab.set_node_off(set())
        conn.color = ft.Colors.SECONDARY if ok else ft.Colors.TERTIARY if "ing" in msg else ft.Colors.ERROR
        cluster_log.append(f"== {msg}")
        session_file.note(msg)
        log_view.dirty = True

    # ---------------------------------------------------------------- tabs
    SENT = "\x00sent "  # marks a command you sent, in the Cluster Log list (shown in amber)

    def send_command(cmd: str) -> None:
        if client is not None:
            client.send(cmd)
            cluster_log.append(SENT + cmd)
            log_view.dirty = True
        else:
            set_status("not connected: set your callsign in Settings")

    def triggers_changed() -> None:
        rt.save_triggers(ctl.triggers)
        watch_tab.rebuild()  # a chip turned on/off on Live Spots shows on the Watch tab

    def watch_changed() -> None:
        rt.save_triggers(ctl.triggers)
        live.rebuild_chips()  # a list going empty/non-empty turns its chip off/on

    def command_sent(cmd: str) -> list[str]:
        rt.settings.remember_command(cmd)
        rt.settings.save()
        return rt.settings.command_history

    blocklist = BlockList.from_dict(rt.blocks)
    ctl.set_blocklist(blocklist)

    def blocklist_changed(bl: BlockList) -> None:
        rt.save_blocks(bl.to_dict())
        ctl.set_blocklist(bl)  # also clears rows it now blocks

    block_tab = BlockTab(blocklist, blocklist_changed, lambda: ctl.blocked_count)

    def block_from_spot(kind: str, value: str) -> None:
        block_tab.add(kind, value)
        page.update()

    def widths_changed(widths: dict) -> None:
        rt.settings.column_widths = widths or None
        rt.settings.save()

    def bands_changed(hidden: list[str]) -> None:
        rt.settings.hidden_bands = hidden
        rt.settings.save()

    live = LiveSpots(ctl, send_command, triggers_changed, columns=rt.settings.columns,
                     distance_unit=rt.settings.distance_unit,
                     history=rt.settings.command_history, on_command=command_sent,
                     on_block=block_from_spot,
                     hidden_bands=rt.settings.hidden_bands, on_bands=bands_changed,
                     widths=rt.settings.column_widths, on_widths=widths_changed,
                     node_off=dxbm.bands_off(set(rt.settings.node_rejected or [])),
                     callsign=rt.settings.callsign, beta=IS_BETA, on_mute=lambda on: speaker.set_muted(on))

    class LogView:
        dirty = False
        list = ft.ListView(expand=True, spacing=0, auto_scroll=True)

        def refresh(self):
            if not self.dirty:
                return False
            self.dirty = False
            self.list.controls = [self._line(line) for line in list(cluster_log)[-400:]]
            return True

        @staticmethod
        def _line(line: str) -> ft.Control:
            if line.startswith(SENT):  # what you sent: amber, so it's easy to find
                return ft.Text(f"> {line[len(SENT):]}", font_family="Consolas", size=13, selectable=True,
                               color=ft.Colors.TERTIARY, weight=ft.FontWeight.BOLD)
            return ft.Text(line, font_family="Consolas", size=13, selectable=True)

    log_view = LogView()
    log_command = CommandBar(send_command, rt.settings.command_history, command_sent, width=520)
    log_cmd_row = ft.Container(
        ft.Row([ft.Text("Command", weight=ft.FontWeight.BOLD), ft.Text("(server)", size=12, color=ft.Colors.ERROR),
                *log_command.controls], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=ft.Padding(0, 6, 0, 0),
        border=ft.Border(top=ft.BorderSide(1, ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE))))

    def log_cmd(cmd: str):
        return lambda e: send_command(cmd)

    # Quick ways to see what the node has stored for you (the dialect's buttons); the answer shows below.
    dialect = [dialect_for(rt.settings.cluster_software)]  # the connected node's (apply_software keeps it current)
    BUTTON_ICONS = {"SH/SETTINGS": ft.Icons.PERSON_OUTLINE, "SH/FILTER": ft.Icons.FILTER_ALT_OUTLINED}
    log_buttons = ft.Row([], spacing=12)

    def set_log_buttons(d) -> None:
        log_buttons.controls = [
            ft.Button(content=ft.Text(b.label), icon=BUTTON_ICONS.get(b.command, ft.Icons.TERMINAL),
                      on_click=log_cmd(b.command), tooltip=b.tooltip) for b in d.quick_buttons()]
    log_note = ft.Container(visible=False)  # DXSpider, AR-Cluster: their commands instead of these buttons

    def apply_software(software: str) -> None:
        """The server's software decides which CC Cluster pages show and which notes."""
        from app.node_types import other  # noqa: PLC0415

        from .node_note import compact_note  # noqa: PLC0415

        t = other(software)
        dialect[0] = dialect_for(software)
        set_log_buttons(dialect[0])
        states_view.set_dialect(dialect[0])
        CommandBar.software = software
        log_buttons.visible = t is None  # CC's two (elsewhere Show my station is on the note's line)
        log_note.visible = t is not None
        log_note.content = compact_note(t, log_command._pick, list(log_buttons.controls)) if t else None
        node_settings.set_software(software)  # examples to read there (the Command box is on Cluster Log)

    log_bar = ft.Row([
        ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=16, color=ft.Colors.ON_SURFACE_VARIANT),
        ft.Text("Saved to", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        ft.Text(str(session_file.path), size=12, font_family="Consolas", selectable=True),
        ft.TextButton(content=ft.Text("Open folder"), icon=ft.Icons.FOLDER_OPEN,
                      on_click=lambda e: cluster_log_mod.show_in_folder(session_file.path),
                      tooltip="Opens the folder with cluster.log selected, to attach it to an email"),
        ft.Text("Commands, replies and messages, with UTC times; the spots are in spots.log beside it. "
                "The password is never written.", size=12, color=ft.Colors.OUTLINE),
    ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True)
    speaker = speech.Speaker()
    notifier = notify.Notifier(lambda: notify.NotifySettings.from_dict(rt.settings.notify))

    def on_window(e) -> None:  # stop the speech process with the app, so it can't keep the folder in use
        if e.type == ft.WindowEventType.CLOSE:
            speaker.close()

    page.window.on_event = on_window
    watch_tab = WatchTab(ctl, watch_changed, speaker, node_off=dxbm.bands_off(set(rt.settings.node_rejected or [])))
    history_tab = HistoryTab(page, history, cluster_log_mod.show_in_folder)

    def call_dxcc(call: str):
        hit = rt.cty.lookup(call) if rt.cty else None
        return hit.dxcc if hit else None

    entity_items = entity_search.build(default_list().current(),
                                       (lambda c: rt.cty.prefix_for(c)) if rt.cty else (lambda c: None))

    def alerts_changed() -> None:
        rt.save_triggers(ctl.triggers)
        live.rebuild_chips()

    alerts_tab = AlertsTab(ctl, alerts_changed, entity_items, speaker, call_lookup=call_dxcc)
    wwv_log = wwv.WwvLog()
    wcy_log = wwv.WwvLog()
    wwv_tab = WwvTab(wwv_log, send_command, wcy_log, lambda kind, n: dialect[0].reports(kind, n))

    def stats_text() -> str:
        if not rt.logbook:
            return "No LoTW logbook yet: use Settings > Sync LoTW."
        st = rt.logbook.stats()
        lines = [f"DXCC confirmed: {st['dxcc_confirmed']} of {st['dxcc_total']} current entities",
                 f"CW {st['dxcc_by_mode']['CW']}   Phone {st['dxcc_by_mode']['PHONE']}   "
                 f"Digital {st['dxcc_by_mode']['DIGI']}", "",
                 f"Challenge: {st['challenge_slots']}"]
        lines += [f"  {b:>5}: {n}" for b, n in st["challenge_by_band"].items()]
        lines += ["", f"Account: {st['account'] or '(none)'}",
                  f"FFMA: {st['ffma_confirmed']} of {st['ffma_total']}",
                  f"VUCC 6m: {st['grids_6m_confirmed']}"]
        return "\n".join(lines)

    def placeholder(title: str, body: str) -> ft.Control:
        return ft.Container(ft.Column([ft.Text(title, size=20, weight=ft.FontWeight.BOLD),
                                       ft.Text(body, font_family="Consolas", selectable=True)],
                                      scroll=ft.ScrollMode.AUTO), padding=20)

    # settings tab
    s = rt.settings
    f_call = ft.TextField(label="Cluster login (callsign-SSID)", value=s.callsign, width=300)
    f_cluster_pw = ft.TextField(label="Password (optional)", password=True,
                                can_reveal_password=True, width=280,
                                value=credentials.load_cluster_password(),
                                tooltip="For sysops: only if your node asks for a password after the callsign. "
                                        "Kept in Windows Credential Manager, not in the settings file.")
    CUSTOM = "__custom__"
    clusters_cache = rt.folder / clusters.FILE  # every type (clusters.json there is 0.9.27's, CC only)
    clusters.load(clusters_cache)
    current = clusters.find(s.cluster_host, s.cluster_port)

    def pick_server(e):
        srv = clusters.by_node(e.control.value)
        if srv:
            f_host.value, f_port.value = srv.host, str(srv.port)

    def typed_server(e):
        srv = clusters.find(f_host.value or "", int(f_port.value) if (f_port.value or "").isdigit() else -1)
        f_server.value = srv.node if srv else CUSTOM

    f_host = ft.TextField(label="Cluster host", value=s.cluster_host, width=300, on_change=typed_server)
    f_port = ft.TextField(label="Port", value=str(s.cluster_port), width=120, on_change=typed_server)

    def server_options():
        shown = list(clusters.servers(s.cluster_list_type or None))
        port = int(f_port.value) if (f_port.value or "").isdigit() else s.cluster_port
        cur = clusters.find(f_host.value or "", port)  # what's typed or picked now
        here = clusters.find(s.cluster_host, s.cluster_port)  # what's saved
        for x in (cur, here):  # the server you're on stays in the list whatever type is picked
            if x is not None and x not in shown:
                shown.insert(0, x)
        return ([ft.DropdownOption(key=x.node, text=x.label) for x in shown]
                + [ft.DropdownOption(key=CUSTOM, text="Other server... (type host and port below)")])

    def pick_type(e):
        s.cluster_list_type = "" if e.control.value == "all" else e.control.value
        keep = f_server.value
        f_server.options = server_options()
        f_server.value = keep if keep == CUSTOM or clusters.by_node(keep) else CUSTOM
        count_note.value = type_count()
        s.save(rt.folder / "settings.json")
        page.update()

    def type_count() -> str:
        n = len(clusters.servers(s.cluster_list_type or None))
        what = clusters.SOFTWARE.get(s.cluster_list_type, "")
        return f"{n} {what + ' ' if what else ''}server{'s' if n != 1 else ''} in the list"

    f_type = ft.Dropdown(
        label="Server type", width=200, value=s.cluster_list_type or "all", on_select=pick_type,
        options=[ft.DropdownOption(key="all", text="All types")]
        + [ft.DropdownOption(key=k, text=v) for k, v in clusters.SOFTWARE.items()],
        tooltip="Show only servers running this software in the list. LRspots's Cluster node\n"
                "settings are for CC Cluster; on other servers use the Command box.")
    count_note = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
    f_server = ft.Dropdown(
        label="Cluster server", width=520, menu_height=420, enable_filter=True, editable=True,
        value=current.node if current else CUSTOM, on_select=pick_server, options=server_options())
    count_note.value = type_count()
    server_note = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)

    # your details for the node's user database: sent at every login, each only if filled in
    f_name = ft.TextField(label="Name (optional)", value=s.station_name, width=220)
    f_qth = ft.TextField(label="QTH (optional)", value=s.station_qth, width=300, hint_text="Town, State")
    station_row = ft.Column([
        ft.Row([f_name, f_qth], spacing=12, wrap=True),
        ft.Text("Your station, for the node's user list: sent each time LRspots logs in, with that node's own "
                "commands, with your grid from My grid (the node works out your lat / lon from it). "
                "Leave a box blank to send nothing for it. "
                "Show my station on Cluster Log shows what the node has.",
                size=12, color=ft.Colors.ON_SURFACE_VARIANT),
    ], spacing=6)

    async def save_settings(e):
        new_host = (f_host.value or "").strip()
        try:
            new_port = int(f_port.value)
        except (TypeError, ValueError):
            settings_note.value = "Port must be a number"
            return
        name = " ".join((f_name.value or "").split())
        qth = " ".join((f_qth.value or "").split())
        new_call = (f_call.value or "").strip().upper()
        same_login = (new_call == s.callsign and (new_host.lower(), new_port) == (s.cluster_host.lower(), s.cluster_port)
                      and (f_cluster_pw.value or "") == credentials.load_cluster_password())
        if same_login and client is not None:
            # only Name / QTH changed: save them and tell the node now, no reconnect
            changed = (name, qth) != (s.station_name, s.station_qth)
            s.station_name, s.station_qth = name, qth
            s.save(rt.folder / "settings.json")
            sent = dialect[0].station(Station(name, qth)) if changed else []
            for cmd in sent:
                send_command(cmd)
            settings_note.value = (f"Saved, and sent to the node: {', '.join(sent)}" if sent else
                                   "Saved. Nothing to change on the node." if not changed else
                                   "Saved (this node doesn't keep a name or QTH).")
            e.page.update()
            return
        s.callsign = new_call
        s.station_name, s.station_qth = name, qth
        live.set_callsign(s.callsign)
        ctl.set_my_call(s.callsign)
        pw_ok = credentials.save_cluster_password(f_cluster_pw.value or "")
        listed = clusters.find(new_host, new_port)
        if listed is not None:
            s.cluster_software = listed.software
        elif (new_host.lower(), new_port) != (s.cluster_host.lower(), s.cluster_port):
            s.cluster_software = ""  # a server not in the list: learned from its welcome text
        s.cluster_host, s.cluster_port = new_host, new_port
        s.save(rt.folder / "settings.json")
        settings_note.value = "Saved. Reconnecting..." if pw_ok else \
            "Saved, but the cluster password couldn't be stored (Windows Credential Manager unavailable)."
        ctl.clear()  # a fresh start on Live Spots for the (possibly new) server
        await start_cluster()

    # ---- spot table: my grid, units, columns (applied at once, saved at once)
    display_note = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)

    def save_display():
        s.save(rt.folder / "settings.json")

    def on_my_grid(e):
        g = (f_my_grid.value or "").strip().upper()
        try:
            if g:
                from engine.geo import grid_to_latlon

                grid_to_latlon(g)
        except ValueError:
            display_note.value = f"{g} isn't a grid square"
            return
        s.my_grid = g
        ctl.set_home_grid(s.home_grid())
        ctl.restyle()
        display_note.value = f"Bearings and distances from {s.home_grid() or '(no grid set)'}"
        save_display()

    def on_unit(e):
        s.distance_unit = e.control.value
        live.set_columns(s.columns, s.distance_unit)
        save_display()

    known_cols = [c.key for c in COLUMNS]
    col_label = {c.key: c.label for c in COLUMNS}
    col_list = ft.Column(spacing=0)

    def set_cols(order: list[str]) -> None:
        s.columns = columns_mod.clean(order, known_cols)
        live.set_columns(s.columns, s.distance_unit)
        draw_cols()
        save_display()

    def draw_cols() -> None:
        """Shown columns first, in table order (left to right = top to bottom),
        with arrows to move them; then the hidden ones."""
        shown = columns_mod.clean(s.columns, known_cols)
        rows = []
        for k, on in columns_mod.rows(s.columns, known_cols):
            i = shown.index(k) if on else -1
            rows.append(ft.Row([
                ft.Checkbox(value=on, on_change=lambda e, k=k: set_cols(
                    columns_mod.toggle(s.columns, k, bool(e.control.value)))),
                ft.Container(ft.Text(col_label[k], color=None if on else ft.Colors.OUTLINE), width=260),
                ft.IconButton(icon=ft.Icons.ARROW_UPWARD, icon_size=16, tooltip="Move left",
                              visible=on, disabled=i <= 0,
                              on_click=lambda e, k=k: set_cols(columns_mod.move(s.columns, k, -1))),
                ft.IconButton(icon=ft.Icons.ARROW_DOWNWARD, icon_size=16, tooltip="Move right",
                              visible=on, disabled=not on or i >= len(shown) - 1,
                              on_click=lambda e, k=k: set_cols(columns_mod.move(s.columns, k, 1))),
            ], spacing=0, height=36, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        col_list.controls = rows

    def reset_cols(e) -> None:
        set_cols(settings_mod.Settings().columns)

    acct_grid = (rt.settings.get_default_account().grids[0]
                 if rt.settings.get_default_account() and rt.settings.get_default_account().grids else "")
    f_my_grid = ft.TextField(label="My grid (4 or 6 characters)", value=s.my_grid, width=240,
                             hint_text=f"blank = {acct_grid}" if acct_grid else "e.g. EM50xx",
                             on_blur=on_my_grid, on_submit=on_my_grid)
    f_unit = ft.RadioGroup(value=s.distance_unit, on_change=on_unit,
                           content=ft.Row([ft.Radio(value="mi", label="Miles"), ft.Radio(value="km", label="Kilometres")]))
    draw_cols()
    def apply_band_colors():
        live.set_band_colors(band_colors_mod.text_colors(s.band_colors, s.theme == "light"))

    def on_theme(e):
        s.theme = "light" if sw_light.value else "dark"
        page.theme_mode = ft.ThemeMode.LIGHT if s.theme == "light" else ft.ThemeMode.DARK
        save_display()
        apply_band_colors()  # each colour has a dark- and a light-theme shade
        draw_band_colors()
        page.update()

    sw_light = ft.Switch(label="Light theme", value=s.theme == "light", on_change=on_theme)

    # ---- band text colours on Live Spots (one of a few fixed colours each)
    band_grid = ft.Row(wrap=True, spacing=10, run_spacing=8, width=760)

    def swatch(name: str) -> ft.Control:
        h = band_colors_mod.hex_for(name, s.theme == "light")
        if h is None:
            return ft.Container(ft.Text("Aa", size=11, color=ft.Colors.ON_SURFACE), width=22, height=16,
                                alignment=ft.Alignment.CENTER,
                                border=ft.Border.all(1, ft.Colors.OUTLINE), border_radius=3)
        return ft.Container(width=22, height=16, bgcolor=h, border_radius=3,
                            border=ft.Border.all(1, ft.Colors.with_opacity(0.3, ft.Colors.ON_SURFACE)))

    def set_band_color(band: str, name: str):
        def go(e):
            if name == band_colors_mod.NORMAL:
                s.band_colors.pop(band, None)
            else:
                s.band_colors[band] = name
            save_display()
            apply_band_colors()
            draw_band_colors()
            page.update()
        return go

    def draw_band_colors():
        s.band_colors = band_colors_mod.clean(s.band_colors)
        cells = []
        for band in ALL_BANDS:
            cur = s.band_colors.get(band, band_colors_mod.NORMAL)
            h = band_colors_mod.hex_for(cur, s.theme == "light")
            items = [ft.PopupMenuItem(content=ft.Row([swatch(n), ft.Text(n)], spacing=8),
                                      on_click=set_band_color(band, n)) for n in band_colors_mod.NAMES]
            cells.append(ft.Container(ft.Row([
                ft.Text(band, width=40, weight=ft.FontWeight.BOLD, color=h),
                ft.PopupMenuButton(content=ft.Row([swatch(cur), ft.Text(cur, size=13),
                                                   ft.Icon(ft.Icons.ARROW_DROP_DOWN, size=18)], spacing=6, tight=True),
                                   items=items, tooltip=f"Text colour for {band} spots"),
            ], spacing=6, tight=True), width=240, height=32))
        band_grid.controls = cells

    def reset_band_colors(e):
        s.band_colors = {}
        save_display()
        apply_band_colors()
        draw_band_colors()
        page.update()

    draw_band_colors()
    apply_band_colors()
    theme_section = ft.Column([
        ft.Text("Appearance", size=16, weight=ft.FontWeight.BOLD), sw_light,
        ft.Row([ft.Text("Band colours on Live Spots"),
                ft.TextButton(content=ft.Text("All normal"), on_click=reset_band_colors)],
               vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Text("Text colour for each band's spots. Two bands can share a colour. "
                "A highlight's colour (Watch, Challenge, an alarm...) fills the DX call and the Alerts column.",
                size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        band_grid,
    ], spacing=6)

    # ---- how long Live Spots keeps spots (in memory; search/bands look through them all)
    KEEP_CHOICES = (5, 10, 15, 20, 30, 45, 60, 90, 120)

    def on_keep(e):
        try:
            s.spot_minutes = int(f_keep.value)
        except (TypeError, ValueError):
            return
        ctl.set_keep_minutes(s.spot_minutes)
        save_display()
        page.update()

    keep_now = s.spot_minutes if s.spot_minutes in KEEP_CHOICES else 20
    f_keep = ft.Dropdown(label="Keep spots for", value=str(keep_now), width=170, on_select=on_keep,
                         options=[ft.DropdownOption(key=str(m), text=f"{m} minutes") for m in KEEP_CHOICES])
    keep_note = ft.Text("Spots are kept in memory only, and cleared when the app closes or reconnects. "
                        "Search and the band tick boxes look through all of them.",
                        size=12, color=ft.Colors.ON_SURFACE_VARIANT, width=520)

    display_section = ft.Column([
        ft.Text("Spot table", size=16, weight=ft.FontWeight.BOLD),
        ft.Row([f_my_grid, ft.Container(width=20), ft.Text("Distance in:"), f_unit],
               vertical_alignment=ft.CrossAxisAlignment.CENTER),
        display_note,
        ft.Row([f_keep, keep_note], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=16),
        ft.Row([ft.Text("Columns to show, in order (top = leftmost):"),
                ft.TextButton(content=ft.Text("Reset to standard"), on_click=reset_cols)],
               vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Text("Tick to show; the arrows move a shown column left or right in the spot table.",
                size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        ft.Container(col_list, border=ft.Border.all(1, ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)),
                     border_radius=6, padding=ft.Padding(6, 4, 6, 4), width=440),
    ], spacing=8)

    # ---- data: CTY.DAT and LoTW
    def show_fills(award: str | None = None, band: str = "6m") -> None:
        """New confirmations: one award's (a tab's button) or all of them (Settings > Data)."""
        page.show_dialog(fills_dialog(page, lotw_files.load_fills(rt.folder), open_lotw_folder, award, band))

    def open_lotw_folder(e=None) -> None:
        d = lotw_files.folder(rt.folder)
        d.mkdir(parents=True, exist_ok=True)
        cluster_log_mod.show_in_folder(d / lotw_files.MERGED)

    ChallengeView.on_new_confirmations = staticmethod(show_fills)  # DXCC too (DxccView)
    GridAwardView.on_new_confirmations = staticmethod(show_fills)  # FFMA, VUCC
    challenge = ChallengeView(rt.logbook, rt.cty)
    dxcc_view = DxccView(rt.logbook, rt.cty)
    def set_was_place(p: str) -> None:  # States tab's "Count QSOs made from"
        rt.settings.was_place = p
        rt.settings.save()  # new spots are judged against it at once

    states_view = StatesView(rt.logbook, rt.cty, send_command, lambda: client is not None, set_was_place)
    states_view.set_dialect(dialect[0])

    def set_marathon_challenge(on: bool) -> None:  # the Marathon tab's Challenge switch
        rt.settings.marathon_challenge = on
        rt.settings.save()
        apply_award_switches()

    marathon_view = MarathonView(rt.logbook, rt.cty, rt.settings.marathon_challenge, set_marathon_challenge)
    ffma = ffma_view(rt.logbook)
    vucc = vucc_view(rt.logbook)
    cty_path = rt.folder / "cty.dat"
    logbook_path = rt.folder / "logbook.json"

    def cty_text() -> str:
        v = cty_update.installed_version(cty_path)
        return f"CTY.DAT: {cty_update.nice_version(v)}" if cty_path.exists() else "CTY.DAT: not installed"

    def lotw_text() -> str:
        lb = rt.logbook
        if lb is None:
            return "LoTW: not synced yet"
        st = lb.stats()
        ffma_part = f", FFMA {st['ffma_confirmed']}/{st['ffma_total']}" if s.show_ffma else ""
        return (f"LoTW: last sync {lb.last_sync or 'unknown'}. DXCC {st['dxcc_confirmed']}/{st['dxcc_total']}, "
                f"Challenge {st['challenge_slots']}{ffma_part}")

    cty_status = ft.Text(cty_text())
    lotw_status = ft.Text(lotw_text())
    cty_btn = ft.Button(content=ft.Text("Get latest CTY.DAT"), icon=ft.Icons.DOWNLOAD)

    def apply_cty() -> None:
        rt.cty = CtyDat(cty_path)
        ctl.cty = challenge.cty = dxcc_view.cty = marathon_view.cty = rt.cty
        ctl.set_my_call(rt.settings.callsign)
        rt.problems = [p for p in rt.problems if "cty.dat" not in p.lower()]
        problems.controls = [ft.Text(p, color=ft.Colors.TERTIARY) for p in rt.problems]
        challenge.reload()
        dxcc_view.reload()
        ctl.restyle()

    async def get_cty(e=None) -> None:
        cty_btn.disabled = True
        cty_status.value = "CTY.DAT: downloading from country-files.com..."
        page.update()
        try:
            msg = await asyncio.to_thread(cty_update.download, cty_path)
            apply_cty()
            cty_status.value = msg
        except cty_update.CtyUpdateError as err:
            cty_status.value = f"CTY.DAT not updated: {err}"
        finally:
            cty_btn.disabled = False
            page.update()

    cty_btn.on_click = get_cty

    async def load_cty(path: str | None) -> None:
        path = (path or "").strip().strip('"')
        if not path:
            return
        try:
            msg = await asyncio.to_thread(cty_update.load_file, Path(path), cty_path)
            apply_cty()
            cty_status.value = msg + " (from your file)"
            log.info("CTY.DAT loaded from %s: %s", path, msg)
        except cty_update.CtyUpdateError as err:
            cty_status.value = f"CTY.DAT not loaded: {err}"
            log.warning("CTY.DAT from %s not loaded: %s", path, err)
        page.update()

    def pick_cty(e) -> None:
        file_dialog(
            "Load CTY.DAT from a file",
            "For when Get latest CTY.DAT can't get through (a VPN, for example). In your browser, open\n"
            f"{cty_update.URL}\n"
            "and save the file. Then pick it here. The app checks it before it replaces your current copy.",
            "CTY.DAT file", str(Path.home() / "Downloads" / "cty.dat"), r"C:\Users\you\Downloads\cty.dat",
            ["dat", "DAT"], "Load", ft.Icons.UPLOAD_FILE, load_cty)

    def apply_logbook(lb) -> None:
        lb.account = rt.settings.get_default_account() or lb.account
        lb.was_place = rt.settings.was_place or None
        rt.logbook, rt.needs = lb, NeedsProvider(lb)
        ctl.needs = rt.needs
        for v in (challenge, dxcc_view, states_view, marathon_view, ffma, vucc):
            v.logbook = lb
            v.reload()
        rt.problems = [p for p in rt.problems if "logbook" not in p.lower()]
        problems.controls = [ft.Text(p, color=ft.Colors.TERTIARY) for p in rt.problems]
        lotw_status.value = lotw_text()
        ctl.restyle()

    # ---- ADIF import: your logger's QSOs as "worked" (W)
    def adif_text() -> str:
        imp = rt.logbook.adif_import if rt.logbook else None
        if not imp:
            return "ADIF: not imported. W marks (worked, not confirmed) come from your logger's ADIF."
        paper = f", {imp['paper']:,} paper cards" if imp.get("paper") else ""
        return (f"ADIF: last import {imp.get('file') or 'a file'}, {imp.get('qsos', 0):,} QSOs{paper}, "
                f"{imp.get('when') or '?'}")

    adif_status = ft.Text(adif_text(), size=13)

    async def import_adif(path: str | None) -> bool:
        path = (path or "").strip().strip('"')
        if not path:
            return False
        if LOTW_JOB.running:
            adif_status.value, adif_status.color = "ADIF: wait until the LoTW sync has finished.", ft.Colors.TERTIARY
            page.update()
            return False
        if rt.logbook is None:
            rt.logbook = Logbook()
        adif_status.value, adif_status.color = "ADIF: reading...", None
        page.update()
        from datetime import date as _date  # noqa: PLC0415

        def work():
            text = Path(path).read_bytes().decode("utf-8", errors="replace")
            counts = rt.logbook.add_worked_adif(text, rt.cty, file=Path(path).name, when=_date.today().isoformat())
            rt.logbook.save(logbook_path)
            return counts

        try:
            counts = await asyncio.to_thread(work)
        except Exception as err:  # wrong path, unreadable file...
            log.warning("ADIF import failed: %s", err)
            adif_status.value, adif_status.color = f"ADIF: couldn't read {path} ({err})", ft.Colors.ERROR
            page.update()
            return False
        log.info("ADIF import %s: %d QSOs, %d used, %d paper cards, %d skipped",
                 path, counts["qsos"], counts["used"], counts["paper"], counts["skipped"])
        # every skipped QSO and why: in app.log, and (up to 300) in the Cluster Log
        cluster_log.append(f"== ADIF import {Path(path).name}: {counts['qsos']:,} QSOs, "
                           f"{counts['used']:,} used ({counts['paper']:,} with a paper card), {counts['skipped']:,} skipped")
        for i, skip in enumerate(counts["skips"]):
            line = skip_line(skip)
            log.warning("ADIF skipped %s", line)
            if i < 300:
                cluster_log.append(f"== ADIF skipped {line}")
        if counts["skipped"] > 300:
            cluster_log.append(f"== ADIF: {counts['skipped'] - 300:,} more skipped: see app.log")
        log_view.dirty = True
        s.adif_file = path
        s.save()
        apply_logbook(rt.logbook)
        adif_status.value = adif_text() + (f" ({counts['skipped']:,} skipped: see the Cluster Log)"
                                           if counts["skipped"] else "")
        adif_status.color = ft.Colors.SECONDARY
        page.update()
        return True

    def file_dialog(title: str, intro: str, label: str, value: str, hint: str, exts: list[str],
                    ok_text: str, ok_icon, on_ok) -> None:
        """A small window: the file's path (typed, pasted or from Browse...), then OK.
        The path box always works, even where the file window doesn't open."""
        path = ft.TextField(label=label, value=value, width=520, dense=True, hint_text=hint, autofocus=True)
        note = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)

        async def browse(_):
            note.value = "Choose the file in the window that opened..."
            page.update()
            try:
                picker = ft.FilePicker()
                page.services.append(picker)
                files = await asyncio.wait_for(
                    picker.pick_files(dialog_title=title, allowed_extensions=exts), timeout=600)
            except Exception as err:  # no file window here: type the path instead
                log.info("file picker unavailable: %s", err)
                note.value = "The file window didn't open. Type or paste the file's full path."
                page.update()
                return
            if files and files[0].path:
                path.value = files[0].path
            note.value = ""
            page.update()

        async def go(_):
            page.pop_dialog()
            await on_ok(path.value)

        page.show_dialog(ft.AlertDialog(
            title=ft.Text(title),
            content=ft.Column([
                ft.Text(intro, size=13),
                ft.Row([path, ft.TextButton(content=ft.Text("Browse..."), icon=ft.Icons.FOLDER_OPEN, on_click=browse)]),
                note], tight=True, spacing=12),
            actions=[ft.TextButton(content=ft.Text("Cancel"), on_click=lambda _: page.pop_dialog()),
                     ft.Button(content=ft.Text(ok_text), icon=ok_icon, on_click=go)]))

    def pick_adif(e) -> None:
        file_dialog(
            "Import ADIF (worked QSOs)",
            "Export an ADIF file from your logger (N1MM, Log4OM, DXKeeper...). Every QSO in it counts as\n"
            "worked: a W on the DXCC and Challenge tabs. A QSO with a paper card received (QSL_RCVD Y)\n"
            "counts as confirmed (a tick with a star). LoTW confirmations still come from the LoTW sync.\n"
            "Importing again adds to what's there; nothing is removed.",
            "ADIF file", s.adif_file or "", r"C:\Logs\mylog.adi", ["adi", "adif"],
            "Import", ft.Icons.UPLOAD_FILE, import_adif)

    def lotw_fills(found) -> None:
        """A LoTW sync's new confirmations, in the Cluster Log and cluster.log (app.log has them too)."""
        lines = ([f"LoTW sync: {len(found)} new confirmation{'s' if len(found) != 1 else ''}"]
                 + [f"LoTW new: {f.line()}" for f in found]) if found else ["LoTW sync: nothing newly confirmed"]
        for line in lines:
            cluster_log.append(f"== {line}")
            session_file.note(line)
        log_view.dirty = True

    def open_lotw(e=None) -> None:
        page.show_dialog(lotw_sync_dialog(page, rt.settings, logbook_path, rt.logbook, apply_logbook, lotw_fills))

    def sync_to_status_bar(msg: str, running: bool) -> None:
        """A small marker in the status bar while a LoTW sync runs; the
        message itself only goes in the tooltip (and the LoTW dialog)."""
        failed = not running and not msg.startswith("Done")
        sync_ring.visible = running
        sync_err.visible = failed
        sync_box.visible = running or failed
        sync_box.tooltip = f"LoTW sync: {msg}\nClick to open"
        page.update()

    LOTW_JOB.listeners.append(sync_to_status_bar)

    def on_optional(e):
        s.show_ffma, s.show_vucc = bool(sw_ffma.value), bool(sw_vucc.value)
        s.show_dxcc = bool(sw_dxcc.value)
        s.show_states = bool(sw_states.value)
        s.show_marathon = bool(sw_marathon.value)
        s.save()
        apply_award_switches()
        build_tabs(keep="Settings")
        lotw_status.value = lotw_text()

    def apply_award_switches() -> None:
        """The built-in highlights follow the award tabs' switches (and the Marathon Challenge's)."""
        for t in apply_switches(list(ctl.triggers), s.show_ffma, s.show_vucc, s.show_dxcc, s.show_states,
                                s.show_marathon, s.marathon_challenge):
            ctl.set_trigger_enabled(t.id, t.enabled)
        rt.save_triggers(ctl.triggers)
        live.rebuild_chips()

    sw_ffma = ft.Switch(label="FFMA tab (Fred Fish Memorial Award: 488 grids on 6m)", value=s.show_ffma,
                        on_change=on_optional)
    sw_vucc = ft.Switch(label="VUCC tab (6m grids)", value=s.show_vucc, on_change=on_optional)
    sw_dxcc = ft.Switch(label="DXCC tab (Mixed, Digital, SSB, CW)", value=s.show_dxcc, on_change=on_optional)
    sw_states = ft.Switch(label="States tab (WAS: the 50 US states, and the node's state filter)",
                          value=s.show_states, on_change=on_optional)
    sw_marathon = ft.Switch(label="Marathon tab (CQ DX Marathon: countries and zones worked this year)",
                            value=s.show_marathon, on_change=on_optional)
    optional_section = ft.Column([
        ft.Text("Award tabs", size=16, weight=ft.FontWeight.BOLD),
        ft.Text("Turn on to show the tab. Each also highlights the spots it still needs (FFMA and VUCC "
                "needed grids, States needed states, Marathon countries and zones not worked this year).",
                size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        sw_dxcc, sw_states, sw_marathon, sw_ffma, sw_vucc], spacing=6)

    # ---- backups: a zip of your files in Documents\N4LR DX Client backups
    backup_note = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)

    def backup_text() -> str:
        found = backup_mod.list_backups(backup_mod.backup_dir())
        where = str(backup_mod.backup_dir())
        if not found:
            return f"No backups yet. They go in {where}"
        return f"{len(found)} backup(s), newest {found[0][1].get('made', '?').replace('T', ' ')[:16]}, in {where}"

    async def do_backup(e):
        try:
            z = await asyncio.to_thread(backup_mod.make_backup, rt.folder, backup_mod.backup_dir(), version=APP_VERSION)
            backup_note.value = f"Saved {z.name}. " + backup_text()
            backup_note.color = ft.Colors.SECONDARY
        except Exception as err:
            backup_note.value = f"Backup failed: {err}"
            backup_note.color = ft.Colors.ERROR
        page.update()

    def open_backups(e):
        d = backup_mod.backup_dir()
        d.mkdir(parents=True, exist_ok=True)
        found = backup_mod.list_backups(d)
        cluster_log_mod.show_in_folder(found[0][0] if found else d / "x")

    def restored_dialog(parts: list[str], safety) -> ft.AlertDialog:
        import os  # noqa: PLC0415
        names = [userfiles_mod.PARTS[p][0] for p in parts]
        lines = [ft.Text(f"Restored: {', '.join(names)}.")]
        if safety is not None:
            lines.append(ft.Text(f"What you had before is saved as {safety.name}, in case you want it back.",
                                 size=12, color=ft.Colors.ON_SURFACE_VARIANT))
        lines.append(ft.Text("The app now closes; start it again to use what you restored."))
        return ft.AlertDialog(modal=True, title=ft.Text("Backup restored"),
                              content=ft.Column(lines, tight=True, spacing=8, width=520),
                              actions=[ft.Button(content=ft.Text("Close the app"), on_click=lambda e: (speaker.close(), os._exit(0)))])

    def when(info) -> str:
        return info.get("made", "?").replace("T", " ")[:16]

    def choose_parts(path, info):
        """Second step: which parts of this backup to put back (all, by default)."""
        parts = info.get("parts") or {}
        boxes = {}
        rows = []
        for key, (label, _files) in userfiles_mod.PARTS.items():
            if key not in parts:
                continue
            boxes[key] = ft.Checkbox(label=label, value=True)
            rows.append(ft.Row([ft.Container(boxes[key], width=170),
                                ft.Text(parts[key], size=12, color=ft.Colors.ON_SURFACE_VARIANT)],
                               vertical_alignment=ft.CrossAxisAlignment.CENTER))
        missing = [label for key, (label, _f) in userfiles_mod.PARTS.items() if key not in parts]
        go_btn = ft.Button(content=ft.Text("Restore"))

        def ticked() -> list[str]:
            return [k for k, cb in boxes.items() if cb.value]

        def on_tick(e):
            go_btn.disabled = not ticked()
            page.update()

        for cb in boxes.values():
            cb.on_change = on_tick

        async def go(e):
            chosen = ticked()
            page.pop_dialog()
            try:
                done, safety = await asyncio.to_thread(
                    backup_mod.restore_backup, path, rt.folder, backup_mod.backup_dir(),
                    parts=chosen, version=APP_VERSION)
            except Exception as err:
                backup_note.value = f"Restore failed: {err}"
                backup_note.color = ft.Colors.ERROR
                page.update()
                return
            page.show_dialog(restored_dialog(done, safety))

        go_btn.on_click = go
        body = [ft.Text("Untick anything you want to keep as it is now. What you have now is backed up first.",
                        size=12, color=ft.Colors.ON_SURFACE_VARIANT), *rows]
        if missing:
            body.append(ft.Text(f"Not in this backup: {', '.join(missing)}.", size=12,
                                color=ft.Colors.ON_SURFACE_VARIANT))
        page.pop_dialog()
        page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Restore the backup from {when(info)}"),
            content=ft.Column(body, tight=True, spacing=6, width=520),
            actions=[ft.TextButton(content=ft.Text("Back"), on_click=lambda e: (page.pop_dialog(), open_restore(None))),
                     ft.TextButton(content=ft.Text("Cancel"), on_click=lambda e: page.pop_dialog()), go_btn]))

    def open_restore(e):
        found = backup_mod.list_backups(backup_mod.backup_dir())
        if not found:
            backup_note.value = "No backups to restore. " + backup_text()
            backup_note.color = ft.Colors.TERTIARY
            page.update()
            return

        def row(path, info):
            bits = [b for b in (info.get("callsign"), f"v{info['app_version']}" if info.get("app_version") else "",
                                "made before a restore" if "before-restore" in path.name else "",
                                "made before the 0.9.13 update" if "before-0.9.13" in path.name else "") if b]
            return ft.ListTile(title=ft.Text(when(info)), subtitle=ft.Text(" · ".join(bits) or path.name),
                               trailing=ft.Button(content=ft.Text("Choose..."),
                                                  on_click=lambda e, p=path, i=info: choose_parts(p, i)),
                               dense=True)

        page.show_dialog(ft.AlertDialog(
            title=ft.Text("Restore a backup"),
            content=ft.Column([
                ft.Text("Pick a backup; next you choose what to put back (everything, unless you untick it).",
                        size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Column([row(p, i) for p, i in found[:30]], scroll=ft.ScrollMode.AUTO,
                          height=min(320, 56 * len(found[:30])), spacing=0),
            ], tight=True, spacing=8, width=560),
            actions=[ft.TextButton(content=ft.Text("Cancel"), on_click=lambda e: page.pop_dialog())]))

    backup_note.value = backup_text()

    data_section = ft.Column([
        ft.Text("Data", size=16, weight=ft.FontWeight.BOLD),
        ft.Row([cty_btn, ft.TextButton(content=ft.Text("Load from file..."), icon=ft.Icons.FOLDER_OPEN,
                                       on_click=pick_cty,
                                       tooltip="Use a cty.dat you downloaded in your browser\n"
                                               "(when Get latest CTY.DAT is blocked, e.g. by a VPN)"),
                cty_status], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=16, wrap=True),
        ft.Row([ft.Button(content=ft.Text("Sync LoTW..."), icon=ft.Icons.SYNC, on_click=open_lotw), lotw_status],
               vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=16),
        ft.Row([ft.TextButton(content=ft.Text("New confirmations"), icon=ft.Icons.FIBER_NEW_OUTLINED,
                              on_click=lambda e: show_fills()),
                ft.TextButton(content=ft.Text("Open LoTW files folder"), icon=ft.Icons.FOLDER_OPEN,
                              on_click=open_lotw_folder,
                              tooltip="lotw-confirmations.adi: every LoTW confirmation, as ADIF\n"
                                      "downloads\\: each download as LoTW sent it (the latest 10)")],
               spacing=12),
        ft.Row([ft.Button(content=ft.Text("Import ADIF..."), icon=ft.Icons.UPLOAD_FILE, on_click=pick_adif,
                          tooltip="Your logger's ADIF export: every QSO counts as worked (W on the DXCC and\n"
                                  "Challenge tabs); one with a paper card received counts as confirmed (a tick with a star)."),
                adif_status], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=16),
        ft.Row([ft.Button(content=ft.Text("Back up now"), icon=ft.Icons.SAVE, on_click=do_backup),
                ft.Button(content=ft.Text("Restore..."), icon=ft.Icons.RESTORE, on_click=open_restore),
                ft.TextButton(content=ft.Text("Open backups folder"), icon=ft.Icons.FOLDER_OPEN, on_click=open_backups)],
               vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=12),
        backup_note,
    ], spacing=10)

    problems = ft.Column([ft.Text(p, color=ft.Colors.TERTIARY) for p in rt.problems])
    app_settings = ft.Container(ft.Column(
        [ft.Row([f_call, f_cluster_pw], spacing=16),
         station_row,
         ft.Row([f_type, count_note], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
         f_server, ft.Row([f_host, f_port]),
         server_note,
         ft.Button(content=ft.Text("Save"), on_click=save_settings,
                   tooltip="Saves. A new login, password or server reconnects; a new Name or QTH\n"
                           "is just sent to the node you're on."), settings_note,
         ft.Divider(), data_section,
         ft.Divider(), theme_section,
         ft.Divider(), display_section,
         ft.Divider(), optional_section,
         ft.Divider(), ft.Text(f"Data folder: {rt.folder}", selectable=True), problems],
        spacing=12, scroll=ft.ScrollMode.AUTO), padding=ft.Padding(20, 20, 20, 20))

    # Settings has three inner tabs: this app (local), phone notifications and the cluster node (server)
    from . import node_note  # noqa: PLC0415

    node_note.callsign = lambda: s.callsign  # the examples show your call, SSID and all
    if s.cluster_startup is None:
        s.cluster_startup = {}
    node_settings = NodeSettings(send_command, lambda: client is not None, s.cluster_startup, s.save)
    apply_software(s.cluster_software)  # until the node says otherwise when connecting

    def save_notify(cfg) -> None:
        s.notify = cfg.to_dict()
        s.save()

    notify_tab = NotifyTab(page, lambda: notify.NotifySettings.from_dict(s.notify), save_notify, s.callsign)
    settings_tabs = ft.Tabs(length=3, selected_index=0, expand=True, content=ft.Column([
        ft.TabBar(tabs=[ft.Tab(label="This app (local)", icon=ft.Icons.COMPUTER),
                        ft.Tab(label="Notifications", icon=ft.Icons.PHONE_ANDROID),
                        ft.Tab(label="Cluster node (server)", icon=ft.Icons.DNS)],
                  tab_alignment=ft.TabAlignment.START),
        ft.TabBarView(controls=[app_settings, ft.Container(notify_tab.control, padding=ft.Padding(20, 12, 20, 20)),
                                ft.Container(node_settings.control, padding=ft.Padding(20, 12, 20, 20))],
                      expand=True),
    ], expand=True, spacing=0))
    settings_tab = ft.Container(ft.Column([ft.Text("Settings", size=20, weight=ft.FontWeight.BOLD), settings_tabs],
                                          spacing=4, expand=True), padding=ft.Padding(20, 12, 20, 0))

    def show_whats_new(entries=None) -> None:
        notes = whats_new.load()
        page.show_dialog(whats_new_dialog(page, APP_VERSION, entries if entries is not None else notes[:3],
                                          faq_url=updates.REPO_URL + "/blob/main/docs/FAQ.md"))

    help_tab = HelpTab(APP_VERSION, on_whats_new=lambda e: show_whats_new())
    pad = ft.Padding(0, 8, 0, 0)
    all_tabs = [
        ("Live Spots", ft.Icons.CELL_TOWER, ft.Container(live.control, padding=pad)),
        ("Challenge", ft.Icons.EMOJI_EVENTS, ft.Container(challenge.control, padding=pad)),
        ("DXCC", ft.Icons.PUBLIC, ft.Container(dxcc_view.control, padding=pad)),
        ("States", ft.Icons.FLAG_OUTLINED, ft.Container(states_view.control, padding=pad)),
        ("Marathon", ft.Icons.DIRECTIONS_RUN, ft.Container(marathon_view.control, padding=pad)),
        ("FFMA", ft.Icons.GRID_ON, ft.Container(ffma.control, padding=pad)),
        ("VUCC", ft.Icons.MAP, ft.Container(vucc.control, padding=pad)),
        ("Alarms", ft.Icons.NOTIFICATIONS_ACTIVE, ft.Container(alerts_tab.control, padding=pad)),
        ("Watch", ft.Icons.VISIBILITY, ft.Container(watch_tab.control, padding=pad)),
        ("Block", ft.Icons.BLOCK, ft.Container(block_tab.control, padding=pad)),
        ("History", ft.Icons.HISTORY, ft.Container(history_tab.control, padding=pad)),
        ("WWV", ft.Icons.WAVES, ft.Container(wwv_tab.control, padding=pad)),
        ("Cluster Log", ft.Icons.TERMINAL, ft.Container(ft.Column([log_buttons, log_note, log_bar, log_view.list, log_cmd_row], spacing=6,
                                                                  expand=True), padding=10)),
        ("Settings", ft.Icons.SETTINGS, settings_tab),
        ("Help", ft.Icons.HELP_OUTLINE, ft.Container(help_tab.control, padding=pad)),
    ]
    tab_defs: list = []
    tab_bar = ft.TabBar(tabs=[], tab_alignment=ft.TabAlignment.START, scrollable=True)
    tab_view = ft.TabBarView(controls=[], expand=True)
    def tab_changed(e) -> None:
        name = tab_defs[tabs.selected_index][0]
        if name == "Help":
            help_tab.check_once(page)
        elif name == "History":  # new spots may have been saved since it was drawn
            history_tab.refresh()
            page.update()

    tabs = ft.Tabs(length=1, selected_index=0, expand=True, on_change=tab_changed,
                   content=ft.Column([
                       # your callsign with SSID (and BETA) at the right end of the tab bar, on every tab
                       ft.Stack([tab_bar, ft.Container(live.call_badge, right=16, top=0, bottom=0,
                                                       alignment=ft.Alignment.CENTER_RIGHT)]),
                       tab_view], expand=True, spacing=0))

    def build_tabs(keep: str | None = None) -> None:
        """Show the tabs, leaving out FFMA / VUCC when they're turned off."""
        hidden = {n for n, on in (("DXCC", s.show_dxcc), ("States", s.show_states),
                                  ("Marathon", s.show_marathon), ("FFMA", s.show_ffma),
                                  ("VUCC", s.show_vucc)) if not on}
        tab_defs[:] = [t for t in all_tabs if t[0] not in hidden]
        tab_bar.tabs = [ft.Tab(label=n, icon=i) for n, i, _ in tab_defs]
        tab_view.controls = [c for _, _, c in tab_defs]
        tabs.length = len(tab_defs)
        names = [n for n, _, _ in tab_defs]
        tabs.selected_index = names.index(keep) if keep in names else 0

    build_tabs()

    page.add(ft.Container(ft.Column([status_bar, tabs], expand=True, spacing=4), padding=10, expand=True))

    # ---------------------------------------------------------------- cluster
    def on_spot(spot):
        alerts = ctl.on_spot(spot)
        for a in alerts:
            for x in a.trigger.actions:
                if isinstance(x, dict) and x.get("type") == "voice":
                    speaker.alert(speech.alert_text(x.get("text") or "{call} on {band}", spot))
        if alerts:  # phone: what the Alerts column shows (ATNO beats Challenge), not what it hides
            row = ctl.rows[0] if ctl.rows and ctl.rows[0].spot is spot else None
            shown = set(row.hits) if row else {a.trigger.id for a in alerts}
            notifier.on_alerts(spot, [a.trigger for a in alerts if a.trigger.id in shown],
                               lambda t: alert_label(t.id, t.name, spot), row.country if row else None)

    def on_text(line: str):
        cluster_log.append(line)
        log_view.dirty = True
        reply = dialect[0].read(line)  # what the node said about its filters, in its own words
        if reply is not None and reply.kind == "time":  # the node's time filter, one band per line (Ask / Tell)
            node_settings.set_time(reply.band, reply.start, reply.stop)
            return
        if reply is not None and reply.kind == "states":  # the node's state filter (States tab: Ask / Tell)
            states_view.filter_panel.show_reply(reply)
            return
        if reply is not None and reply.kind == "refused":
            node_settings.refused(reply.slot)
            return
        if reply is not None and reply.kind == "rejected":  # the node's band settings (Ask / Tell): tick the boxes
            rejected = set(reply.slots)
            node_settings.set_rejected(rejected)
            live.set_node_off(dxbm.bands_off(rejected))  # Live Spots shows only bands the node sends
            watch_tab.set_node_off(dxbm.bands_off(rejected))  # and so does the Watch list
            if sorted(rejected) != sorted(rt.settings.node_rejected or []) or rt.settings.node_rejected is None:
                rt.settings.node_rejected = sorted(rejected)
                rt.settings.save()
            return
        wcy = wwv.parse_wcy_line(line)  # first: a WCY row would also pass as WWV
        if wcy is not None:
            wcy_log.add(wcy)
            return
        report = wwv.parse_line(line)
        if report is not None:
            wwv_log.add(report)

    cluster_task: list = []

    async def start_cluster():
        nonlocal client
        if client is not None:
            client.stop()
            client = None
        if not s.callsign:
            set_status("not connected: set your callsign in Settings")
            tabs.selected_index = [n for n, _, _ in tab_defs].index("Settings")
            return
        cfg = ClusterConfig(host=s.cluster_host, port=s.cluster_port, callsign=s.callsign,
                            password=credentials.load_cluster_password(), init_commands=list(s.cluster_init),
                            software=s.cluster_software,
                            other_init={k: list(v) for k, v in (s.cluster_startup or {}).items()},
                            station=Station(s.station_name, s.station_qth, s.home_grid() or ""))
        new = ClusterClient(cfg, on_spot, on_text, None,
                            on_raw=lambda d, line: session_file.sent(line) if d == ">" else session_file.received(line))

        def status(msg: str, me=new) -> None:
            # A replaced connection can still report on its way out (a failed lookup
            # of the old address, then "Disconnected"): keep that off the status line,
            # which belongs to the connection in use.
            if me is client:
                set_status(msg)
            else:
                log.info("old cluster connection: %s", msg)
        new.on_status = status
        client = new
        cluster_task.append(page.run_task(client.run))

    # ---------------------------------------------------------------- timers
    async def refresh_loop():
        tick = 0
        while True:
            changed = live.refresh() | log_view.refresh() | wwv_tab.refresh() | block_tab.refresh_count()
            tick += 1
            if tick % 2 == 0:  # once a second
                rate.value = f"Rate: {ctl.rate_per_min()}/min"
                utc.value = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
                changed = True
            if tick % 60 == 1:  # every 30 s is plenty for an "h m" countdown
                update_sun()
            if changed:
                try:
                    page.update()
                except RuntimeError:  # window closed: the session is gone, stop quietly
                    return
            await asyncio.sleep(REFRESH_S)

    async def lotw_users_loop():
        while True:
            lotw_note.value = lotw_note.tooltip = await asyncio.to_thread(rt.lotw_users.load_or_refresh, rt.lotw_users_path)
            ctl.restyle()
            await asyncio.sleep(24 * 3600)

    page.run_task(refresh_loop)
    async def solar_loop():
        while True:  # N0NBH updates every few hours; once an hour, like the old app
            data = await asyncio.to_thread(solar.fetch)
            if data is not None:
                solar_t.value = data.line()
                solar_t.tooltip = f"N0NBH, updated {data.updated}"
            await asyncio.sleep(3600)

    async def clusters_ready():
        await asyncio.to_thread(clusters.load, clusters_cache)

    async def cluster_list_loop():
        while True:  # weekly, the repo's copy of the dxcluster.info list (CC Cluster nodes with no error)
            msg = await asyncio.to_thread(clusters.refresh_if_old, clusters_cache)
            server_note.value = (f"{msg}, from dxcluster.info (via the app's GitHub page). Updated weekly; "
                                 "servers that failed their check are left out.")
            keep = f_server.value
            f_server.options = server_options()
            f_server.value = keep if keep == CUSTOM or clusters.by_node(keep) else CUSTOM
            count_note.value = type_count()
            await asyncio.sleep(6 * 3600)  # look again every 6 h; it only downloads when a week old

    page.run_task(lotw_users_loop)
    page.run_task(cluster_list_loop)
    page.run_task(solar_loop)

    async def after_first_run() -> None:
        s.save(rt.folder / "settings.json")
        f_call.value = s.callsign
        f_name.value, f_qth.value = s.station_name, s.station_qth
        cur = clusters.find(s.cluster_host, s.cluster_port)
        f_server.value = cur.node if cur else CUSTOM
        f_host.value, f_port.value = s.cluster_host, str(s.cluster_port)
        f_my_grid.value = s.my_grid
        ctl.set_home_grid(s.home_grid())
        ctl.set_my_call(s.callsign)
        update_sun()
        if rt.logbook:
            apply_logbook(rt.logbook)  # picks up the new account
        tabs.selected_index = 0
        await start_cluster()
        if rt.logbook is None:  # offer LoTW right away
            open_lotw()
        page.update()

    if not cty_path.exists():
        page.run_task(get_cty)  # no country file yet: fetch it without asking
    if settings_mod.MOVE_FAILED:  # 0.9.24's move from data\ to userdata\ is unfinished: don't ask for a callsign
        folder = settings_mod.data_dir()
        page.show_dialog(ft.AlertDialog(
            modal=True, title=ft.Text("Your files couldn't all be moved"),
            content=ft.Column([
                ft.Text(f"LRspots now keeps your files in {folder}. Moving them there from "
                        f"{folder.parent / settings_mod.OLD_DIR} didn't finish, because another program "
                        "has something in that folder open:"),
                ft.Text(settings_mod.MOVE_FAILED, size=12, color=ft.Colors.ORANGE_300, selectable=True),
                ft.Text("Nothing is lost. Close any Explorer window or editor showing that folder, "
                        "then start LRspots again to finish the move."),
            ], tight=True, spacing=10, width=520),
            actions=[ft.TextButton(content=ft.Text("Close LRspots"), on_click=lambda e: (speaker.close(), os._exit(0)))]))
    elif not s.callsign:
        s.whats_new_seen = APP_VERSION  # a fresh install: the welcome, not What's new
        await clusters_ready()
        page.show_dialog(first_run_dialog(page, s, after_first_run))
    else:
        update_sun()
        await start_cluster()
        new = whats_new.to_show(whats_new.load(), s.whats_new_seen, APP_VERSION)
        if s.whats_new_seen != APP_VERSION:
            s.whats_new_seen = APP_VERSION  # once per version
            s.save(rt.folder / "settings.json")
        if new:
            show_whats_new(new)
    page.update()
