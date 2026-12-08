"""The window: status bar, tabs, and the background tasks (cluster, refresh)."""

from __future__ import annotations

import asyncio
from pathlib import Path
import logging
from collections import deque
from datetime import datetime, timezone

import flet as ft

from services import settings as settings_mod

from app.controller import Controller
from app.runtime import load_runtime
from engine import CtyDat, NeedsProvider
from services import cluster_log as cluster_log_mod
from services import clusters, credentials, cty_update, solar, speech, wwv
from services.cluster import ClusterClient, ClusterConfig
from services.sun import countdown

from app import alerts, entity_search
from app import columns as columns_mod
from app.starter_triggers import apply_switches
from engine import default_list

from app.blocklist import BlockList

from .alerts_tab import AlertsTab
from .block_tab import BlockTab
from .help_tab import HelpTab
from .challenge import ChallengeView
from .grids import ffma_view, vucc_view
from .live_spots import COLUMNS, LiveSpots
from .setup import JOB as LOTW_JOB
from .setup import first_run_dialog, lotw_sync_dialog
from .watch_tab import WatchTab
from .wwv_tab import WwvTab

log = logging.getLogger(__name__)
APP_VERSION = "0.9.7"
REFRESH_S = 0.5


async def offer_legacy_import(page: ft.Page) -> None:
    """A copy starting with an empty data folder, on a PC that has data from
    an earlier version in AppData: ask whether to bring it over. Never automatic,
    so a fresh copy can start fresh."""
    old = settings_mod.legacy_to_import()
    if old is None:
        return
    done: asyncio.Future = asyncio.get_running_loop().create_future()

    def choose(do_import: bool):
        page.pop_dialog()
        if do_import:
            copied = settings_mod.import_legacy(old)
            log.info("imported %s from %s", ", ".join(copied), old)
        if not done.done():
            done.set_result(None)

    page.show_dialog(ft.AlertDialog(
        modal=True,
        title=ft.Text("Settings from an earlier version"),
        content=ft.Column([
            ft.Text("This copy keeps its data in its own folder:"),
            ft.Text(str(settings_mod.data_dir()), font_family="Consolas", size=12, selectable=True),
            ft.Text("Settings, alerts and LoTW data from an earlier version were found in:"),
            ft.Text(str(old), font_family="Consolas", size=12, selectable=True),
            ft.Text("Copy them into this copy, or start fresh? (The old folder is left as it is.)"),
        ], tight=True, spacing=8, width=560),
        actions=[ft.TextButton(content=ft.Text("Start fresh"), on_click=lambda e: choose(False)),
                 ft.Button(content=ft.Text("Copy my settings"), on_click=lambda e: choose(True))],
    ))
    await done


async def main(page: ft.Page):
    page.title = f"N4LR DX Client {APP_VERSION}"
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
    ico = Path(__file__).resolve().parent.parent / "assets" / "icon_windows.ico"
    if ico.exists():  # running from source; a built app has the icon in its .exe
        page.window.icon = str(ico)

    await offer_legacy_import(page)
    rt = await asyncio.to_thread(load_runtime)
    page.theme_mode = ft.ThemeMode.LIGHT if rt.settings.theme == "light" else ft.ThemeMode.DARK
    rt.triggers = alerts.order(apply_switches(rt.triggers, rt.settings.show_ffma, rt.settings.show_vucc))
    rt.save_triggers(rt.triggers)
    ctl = Controller(rt.triggers, rt.cty, rt.needs, rt.lotw_users, home_grid=rt.settings.home_grid())
    client: ClusterClient | None = None
    cluster_log: deque[str] = deque(maxlen=1000)
    session_file = cluster_log_mod.ClusterLogFile(rt.folder / "cluster.log")

    # ---------------------------------------------------------------- status bar
    conn = ft.Text("Cluster: not connected", color=ft.Colors.ERROR, weight=ft.FontWeight.BOLD)
    rate = ft.Text("Rate: 0/min", color=ft.Colors.SECONDARY, weight=ft.FontWeight.BOLD)
    utc = ft.Text("", color=ft.Colors.PRIMARY, weight=ft.FontWeight.BOLD)
    lotw_note = ft.Text("", color=ft.Colors.ON_SURFACE_VARIANT, size=12)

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

    sync_note = ft.Text("", size=13, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
    sync_box = ft.Container(sync_note, width=460, visible=False, tooltip="LoTW sync: click to open",
                            on_click=lambda e: open_lotw())
    status_bar = ft.Row([conn, ft.Container(width=30), rate, ft.Container(width=20), sync_box,
                         ft.Container(expand=True), lotw_note,
                         ft.Container(width=20), sun_box, ft.Container(width=20), solar_t,
                         ft.Container(width=20), utc, ft.Container(width=16),
                         ft.Text(f"v{APP_VERSION}", size=12, color=ft.Colors.OUTLINE,
                                 tooltip=f"N4LR DX Client {APP_VERSION}")],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def set_status(msg: str) -> None:
        ok = msg.startswith("Connected")
        conn.value = f"Cluster: {msg}"
        conn.color = ft.Colors.SECONDARY if ok else ft.Colors.TERTIARY if "ing" in msg else ft.Colors.ERROR
        cluster_log.append(f"== {msg}")
        session_file.note(msg)
        log_view.dirty = True

    # ---------------------------------------------------------------- tabs
    def send_command(cmd: str) -> None:
        if client is not None:
            client.send(cmd)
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

    blocklist = BlockList.from_dict(rt.settings.blocklist)
    ctl.set_blocklist(blocklist)

    def blocklist_changed(bl: BlockList) -> None:
        rt.settings.blocklist = bl.to_dict()
        rt.settings.save()
        ctl.set_blocklist(bl)  # also clears rows it now blocks

    block_tab = BlockTab(blocklist, blocklist_changed, lambda: ctl.blocked_count)

    def block_from_spot(kind: str, value: str) -> None:
        block_tab.add(kind, value)
        page.update()

    live = LiveSpots(ctl, send_command, triggers_changed, columns=rt.settings.columns,
                     distance_unit=rt.settings.distance_unit,
                     history=rt.settings.command_history, on_command=command_sent,
                     on_block=block_from_spot)

    class LogView:
        dirty = False
        list = ft.ListView(expand=True, spacing=0, auto_scroll=True)

        def refresh(self):
            if not self.dirty:
                return False
            self.dirty = False
            self.list.controls = [ft.Text(line, font_family="Consolas", size=13, selectable=True)
                                  for line in list(cluster_log)[-400:]]
            return True

    log_view = LogView()
    log_bar = ft.Row([
        ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=16, color=ft.Colors.ON_SURFACE_VARIANT),
        ft.Text("Saved to", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        ft.Text(str(session_file.path), size=12, font_family="Consolas", selectable=True),
        ft.TextButton(content=ft.Text("Open folder"), icon=ft.Icons.FOLDER_OPEN,
                      on_click=lambda e: cluster_log_mod.show_in_folder(session_file.path),
                      tooltip="Opens the folder with cluster.log selected, to attach it to an email"),
        ft.Text("Everything sent and received, with UTC times (spots too). The password is never written.",
                size=12, color=ft.Colors.OUTLINE),
    ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True)
    speaker = speech.Speaker()
    watch_tab = WatchTab(ctl, watch_changed, speaker)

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
    wwv_tab = WwvTab(wwv_log, send_command)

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
    clusters_cache = rt.folder / "clusters.json"
    clusters.load(clusters_cache)
    current = clusters.find(s.cluster_host, s.cluster_port)

    def pick_server(e):
        srv = clusters.by_node(e.control.value)
        if srv:
            f_host.value, f_port.value = srv.host, str(srv.port)

    def typed_server(e):
        srv = clusters.find(f_host.value or "", int(f_port.value) if (f_port.value or "").isdigit() else -1)
        f_server.value = srv.node if srv else CUSTOM

    def server_options():
        return ([ft.DropdownOption(key=x.node, text=x.label) for x in clusters.servers()]
                + [ft.DropdownOption(key=CUSTOM, text="Other server... (type host and port below)")])

    f_server = ft.Dropdown(
        label="Cluster server (CC Cluster nodes)", width=520, menu_height=420, enable_filter=True, editable=True,
        value=current.node if current else CUSTOM, on_select=pick_server, options=server_options())
    server_note = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
    f_host = ft.TextField(label="Cluster host", value=s.cluster_host, width=300, on_change=typed_server)
    f_port = ft.TextField(label="Port", value=str(s.cluster_port), width=120, on_change=typed_server)
    settings_note = ft.Text("")

    async def save_settings(e):
        s.callsign = (f_call.value or "").strip().upper()
        pw_ok = credentials.save_cluster_password(f_cluster_pw.value or "")
        s.cluster_host = (f_host.value or "").strip()
        try:
            s.cluster_port = int(f_port.value)
        except (TypeError, ValueError):
            settings_note.value = "Port must be a number"
            return
        s.save(rt.folder / "settings.json")
        settings_note.value = "Saved. Reconnecting..." if pw_ok else \
            "Saved, but the cluster password couldn't be stored (Windows Credential Manager unavailable)."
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
    def on_theme(e):
        s.theme = "light" if sw_light.value else "dark"
        page.theme_mode = ft.ThemeMode.LIGHT if s.theme == "light" else ft.ThemeMode.DARK
        save_display()
        page.update()

    sw_light = ft.Switch(label="Light theme", value=s.theme == "light", on_change=on_theme)
    theme_section = ft.Column([ft.Text("Appearance", size=16, weight=ft.FontWeight.BOLD), sw_light], spacing=6)

    display_section = ft.Column([
        ft.Text("Spot table", size=16, weight=ft.FontWeight.BOLD),
        ft.Row([f_my_grid, ft.Container(width=20), ft.Text("Distance in:"), f_unit],
               vertical_alignment=ft.CrossAxisAlignment.CENTER),
        display_note,
        ft.Row([ft.Text("Columns to show, in order (top = leftmost):"),
                ft.TextButton(content=ft.Text("Reset to standard"), on_click=reset_cols)],
               vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Text("Tick to show; the arrows move a shown column left or right in the spot table.",
                size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        ft.Container(col_list, border=ft.Border.all(1, ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)),
                     border_radius=6, padding=ft.Padding(6, 4, 6, 4), width=440),
    ], spacing=8)

    # ---- data: CTY.DAT and LoTW
    challenge = ChallengeView(rt.logbook, rt.cty)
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
        ctl.cty = challenge.cty = rt.cty
        rt.problems = [p for p in rt.problems if "cty.dat" not in p.lower()]
        problems.controls = [ft.Text(p, color=ft.Colors.TERTIARY) for p in rt.problems]
        challenge.reload()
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

    def apply_logbook(lb) -> None:
        lb.account = rt.settings.get_default_account() or lb.account
        rt.logbook, rt.needs = lb, NeedsProvider(lb)
        ctl.needs = rt.needs
        for v in (challenge, ffma, vucc):
            v.logbook = lb
            v.reload()
        rt.problems = [p for p in rt.problems if "logbook" not in p.lower()]
        problems.controls = [ft.Text(p, color=ft.Colors.TERTIARY) for p in rt.problems]
        lotw_status.value = lotw_text()
        ctl.restyle()

    def open_lotw(e=None) -> None:
        page.show_dialog(lotw_sync_dialog(page, rt.settings, logbook_path, rt.logbook, apply_logbook))

    def sync_to_status_bar(msg: str, running: bool) -> None:
        """While a LoTW sync runs (dialog closed or not), show it in the status bar."""
        sync_note.value = ("LoTW sync: " if running else "") + msg
        sync_note.color = ft.Colors.TERTIARY if running else (
            ft.Colors.SECONDARY if msg.startswith("Done") else ft.Colors.ERROR)
        sync_box.visible = True
        page.update()

    LOTW_JOB.listeners.append(sync_to_status_bar)

    def on_optional(e):
        s.show_ffma, s.show_vucc = bool(sw_ffma.value), bool(sw_vucc.value)
        s.save()
        for t in apply_switches(list(ctl.triggers), s.show_ffma, s.show_vucc):
            ctl.set_trigger_enabled(t.id, t.enabled)
        rt.save_triggers(ctl.triggers)
        live.rebuild_chips()
        build_tabs(keep="Settings")
        lotw_status.value = lotw_text()

    sw_ffma = ft.Switch(label="FFMA tab (Fred Fish Memorial Award: 488 grids on 6m)", value=s.show_ffma,
                        on_change=on_optional)
    sw_vucc = ft.Switch(label="VUCC tab (6m grids)", value=s.show_vucc, on_change=on_optional)
    optional_section = ft.Column([
        ft.Text("Grid awards", size=16, weight=ft.FontWeight.BOLD),
        ft.Text("Turn on to show the tab and highlight spots in needed grids.", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        sw_ffma, sw_vucc], spacing=6)

    data_section = ft.Column([
        ft.Text("Data", size=16, weight=ft.FontWeight.BOLD),
        ft.Row([cty_btn, cty_status], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=16),
        ft.Row([ft.Button(content=ft.Text("Sync LoTW..."), icon=ft.Icons.SYNC, on_click=open_lotw), lotw_status],
               vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=16),
    ], spacing=10)

    problems = ft.Column([ft.Text(p, color=ft.Colors.TERTIARY) for p in rt.problems])
    settings_tab = ft.Container(ft.Column(
        [ft.Text("Settings", size=20, weight=ft.FontWeight.BOLD), ft.Row([f_call, f_cluster_pw], spacing=16),
         f_server, ft.Row([f_host, f_port]),
         server_note,
         ft.Button(content=ft.Text("Save and reconnect"), on_click=save_settings), settings_note,
         ft.Divider(), data_section,
         ft.Divider(), theme_section,
         ft.Divider(), display_section,
         ft.Divider(), optional_section,
         ft.Divider(), ft.Text(f"Data folder: {rt.folder}", selectable=True), problems],
        spacing=12, scroll=ft.ScrollMode.AUTO), padding=20)

    help_tab = HelpTab(APP_VERSION)
    pad = ft.Padding(0, 8, 0, 0)
    all_tabs = [
        ("Live Spots", ft.Icons.CELL_TOWER, ft.Container(live.control, padding=pad)),
        ("Challenge", ft.Icons.EMOJI_EVENTS, ft.Container(challenge.control, padding=pad)),
        ("FFMA", ft.Icons.GRID_ON, ft.Container(ffma.control, padding=pad)),
        ("VUCC", ft.Icons.MAP, ft.Container(vucc.control, padding=pad)),
        ("Alerts", ft.Icons.NOTIFICATIONS_ACTIVE, ft.Container(alerts_tab.control, padding=pad)),
        ("Watch", ft.Icons.VISIBILITY, ft.Container(watch_tab.control, padding=pad)),
        ("Block", ft.Icons.BLOCK, ft.Container(block_tab.control, padding=pad)),
        ("WWV", ft.Icons.WAVES, ft.Container(wwv_tab.control, padding=pad)),
        ("Cluster Log", ft.Icons.TERMINAL, ft.Container(ft.Column([log_bar, log_view.list], spacing=6,
                                                                  expand=True), padding=10)),
        ("Settings", ft.Icons.SETTINGS, settings_tab),
        ("Help", ft.Icons.HELP_OUTLINE, ft.Container(help_tab.control, padding=pad)),
    ]
    tab_defs: list = []
    tab_bar = ft.TabBar(tabs=[], tab_alignment=ft.TabAlignment.START, scrollable=True)
    tab_view = ft.TabBarView(controls=[], expand=True)
    def tab_changed(e) -> None:
        if tab_defs[tabs.selected_index][0] == "Help":
            help_tab.check_once(page)

    tabs = ft.Tabs(length=1, selected_index=0, expand=True, on_change=tab_changed,
                   content=ft.Column([tab_bar, tab_view], expand=True, spacing=0))

    def build_tabs(keep: str | None = None) -> None:
        """Show the tabs, leaving out FFMA / VUCC when they're turned off."""
        hidden = {n for n, on in (("FFMA", s.show_ffma), ("VUCC", s.show_vucc)) if not on}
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
                    speaker.say(speech.alert_text(x.get("text") or "{call} on {band}", spot))

    def on_text(line: str):
        cluster_log.append(line)
        log_view.dirty = True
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
                            password=credentials.load_cluster_password(), init_commands=list(s.cluster_init))
        client = ClusterClient(cfg, on_spot, on_text, set_status,
                               on_raw=lambda d, line: session_file.sent(line) if d == ">" else session_file.received(line))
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
            lotw_note.value = await asyncio.to_thread(rt.lotw_users.load_or_refresh, rt.lotw_users_path)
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
        while True:  # weekly, from dxcluster.info; CC Cluster nodes with no error only
            msg = await asyncio.to_thread(clusters.refresh_if_old, clusters_cache)
            server_note.value = f"{msg}, from dxcluster.info. Updated weekly; servers that failed their check are left out."
            keep = f_server.value
            f_server.options = server_options()
            f_server.value = keep if keep == CUSTOM or clusters.by_node(keep) else CUSTOM
            await asyncio.sleep(6 * 3600)  # look again every 6 h; it only downloads when a week old

    page.run_task(lotw_users_loop)
    page.run_task(cluster_list_loop)
    page.run_task(solar_loop)

    async def after_first_run() -> None:
        s.save(rt.folder / "settings.json")
        f_call.value = s.callsign
        cur = clusters.find(s.cluster_host, s.cluster_port)
        f_server.value = cur.node if cur else CUSTOM
        f_host.value, f_port.value = s.cluster_host, str(s.cluster_port)
        f_my_grid.value = s.my_grid
        ctl.set_home_grid(s.home_grid())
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
    if not s.callsign:
        await clusters_ready()
        page.show_dialog(first_run_dialog(page, s, after_first_run))
    else:
        update_sun()
        await start_cluster()
    page.update()
