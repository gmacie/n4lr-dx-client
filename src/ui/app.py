"""The window: status bar, tabs, and the background tasks (cluster, refresh)."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from datetime import datetime, timezone

import flet as ft

from app.controller import Controller
from app.runtime import load_runtime
from services.cluster import ClusterClient, ClusterConfig

from .challenge import ChallengeView
from .grids import ffma_view
from .live_spots import LiveSpots

log = logging.getLogger(__name__)
APP_VERSION = "0.3.0"
REFRESH_S = 0.5


async def main(page: ft.Page):
    page.title = f"N4LR DX Client {APP_VERSION}"
    page.theme_mode = ft.ThemeMode.DARK
    page.window.width = 1400
    page.window.height = 900

    rt = await asyncio.to_thread(load_runtime)
    ctl = Controller(rt.triggers, rt.cty, rt.needs, rt.lotw_users)
    client: ClusterClient | None = None
    cluster_log: deque[str] = deque(maxlen=1000)

    # ---------------------------------------------------------------- status bar
    conn = ft.Text("Cluster: not connected", color=ft.Colors.RED_300, weight=ft.FontWeight.BOLD)
    rate = ft.Text("Rate: 0/min", color=ft.Colors.GREEN_300, weight=ft.FontWeight.BOLD)
    utc = ft.Text("", color=ft.Colors.BLUE_200, weight=ft.FontWeight.BOLD)
    lotw_note = ft.Text("", color=ft.Colors.GREY_400, size=12)
    status_bar = ft.Row([conn, ft.Container(width=30), rate, ft.Container(expand=True), lotw_note,
                         ft.Container(width=20), utc])

    def set_status(msg: str) -> None:
        ok = msg.startswith("Connected")
        conn.value = f"Cluster: {msg}"
        conn.color = ft.Colors.GREEN_300 if ok else ft.Colors.AMBER_300 if "ing" in msg else ft.Colors.RED_300
        cluster_log.append(f"== {msg}")
        log_view.dirty = True

    # ---------------------------------------------------------------- tabs
    def send_command(cmd: str) -> None:
        if client is not None:
            client.send(cmd)
        else:
            set_status("not connected: set your callsign in Settings")

    def triggers_changed() -> None:
        rt.save_triggers(ctl.triggers)

    live = LiveSpots(ctl, send_command, triggers_changed)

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

    def stats_text() -> str:
        if not rt.logbook:
            return "No LoTW logbook yet. Run tools/lotw_sync.py first."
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
    f_host = ft.TextField(label="Cluster host", value=s.cluster_host, width=300)
    f_port = ft.TextField(label="Port", value=str(s.cluster_port), width=120)
    settings_note = ft.Text("")

    async def save_settings(e):
        s.callsign = (f_call.value or "").strip().upper()
        s.cluster_host = (f_host.value or "").strip()
        try:
            s.cluster_port = int(f_port.value)
        except (TypeError, ValueError):
            settings_note.value = "Port must be a number"
            return
        s.save(rt.folder / "settings.json")
        settings_note.value = "Saved. Reconnecting..."
        await start_cluster()

    problems = ft.Column([ft.Text(p, color=ft.Colors.AMBER_300) for p in rt.problems])
    settings_tab = ft.Container(ft.Column(
        [ft.Text("Settings", size=20, weight=ft.FontWeight.BOLD), f_call, ft.Row([f_host, f_port]),
         ft.Button(content=ft.Text("Save and reconnect"), on_click=save_settings), settings_note,
         ft.Divider(), ft.Text(f"Data folder: {rt.folder}", selectable=True), problems],
        spacing=12, scroll=ft.ScrollMode.AUTO), padding=20)

    tab_defs = [
        ("Live Spots", ft.Icons.CELL_TOWER, ft.Container(live.control, padding=ft.Padding(0, 8, 0, 0))),
        ("Challenge", ft.Icons.EMOJI_EVENTS, ft.Container(ChallengeView(rt.logbook, rt.cty).control,
                                                          padding=ft.Padding(0, 8, 0, 0))),
        ("FFMA", ft.Icons.GRID_ON, ft.Container(ffma_view(rt.logbook).control, padding=ft.Padding(0, 8, 0, 0))),
        ("VUCC", ft.Icons.MAP, placeholder("VUCC", stats_text())),
        ("Cluster Log", ft.Icons.TERMINAL, ft.Container(log_view.list, padding=10)),
        ("Settings", ft.Icons.SETTINGS, settings_tab),
    ]
    tabs = ft.Tabs(
        length=len(tab_defs), selected_index=0, expand=True,
        content=ft.Column([
            ft.TabBar(tabs=[ft.Tab(label=n, icon=i) for n, i, _ in tab_defs], tab_alignment=ft.TabAlignment.START,
                      scrollable=True),
            ft.TabBarView(controls=[c for _, _, c in tab_defs], expand=True),
        ], expand=True, spacing=0))

    page.add(ft.Container(ft.Column([status_bar, tabs], expand=True, spacing=4), padding=10, expand=True))

    # ---------------------------------------------------------------- cluster
    def on_spot(spot):
        alerts = ctl.on_spot(spot)
        for a in alerts:
            if any(isinstance(x, dict) and x.get("type") == "voice" for x in a.trigger.actions):
                log.info("voice alert: %s", spot.dx_call)  # speech comes in the next step

    def on_text(line: str):
        cluster_log.append(line)
        log_view.dirty = True

    cluster_task: list = []

    async def start_cluster():
        nonlocal client
        if client is not None:
            client.stop()
            client = None
        if not s.callsign:
            set_status("not connected: set your callsign in Settings")
            tabs.selected_index = len(tab_defs) - 1
            return
        cfg = ClusterConfig(host=s.cluster_host, port=s.cluster_port, callsign=s.callsign,
                            init_commands=list(s.cluster_init))
        client = ClusterClient(cfg, on_spot, on_text, set_status)
        cluster_task.append(page.run_task(client.run))

    # ---------------------------------------------------------------- timers
    async def refresh_loop():
        tick = 0
        while True:
            changed = live.refresh() | log_view.refresh()
            tick += 1
            if tick % 2 == 0:  # once a second
                rate.value = f"Rate: {ctl.rate_per_min()}/min"
                utc.value = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
                changed = True
            if changed:
                page.update()
            await asyncio.sleep(REFRESH_S)

    async def lotw_users_loop():
        while True:
            lotw_note.value = await asyncio.to_thread(rt.lotw_users.load_or_refresh, rt.lotw_users_path)
            ctl.restyle()
            await asyncio.sleep(24 * 3600)

    page.run_task(refresh_loop)
    page.run_task(lotw_users_loop)
    await start_cluster()
    page.update()
