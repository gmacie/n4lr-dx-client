"""Live Spots tab: filter row, command row with trigger chips, spot table,
band panel. Same layout as the old app.

The table is a ListView of plain Rows (not a DataTable): much cheaper to
rebuild, and it's only rebuilt on the refresh timer when something changed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import flet as ft

from app import columns as columns_mod
from app import sorting
from app.controller import ALL_BANDS, Controller, SpotRow

GREEN = ft.Colors.GREEN
ORANGE = ft.Colors.ORANGE
DIVIDER = ft.Colors.with_opacity(0.20, ft.Colors.ON_SURFACE)
# on a coloured (highlighted) row a light line vanishes: use a darker, thicker one

KM_PER_MILE = 1.609344


@dataclass(frozen=True)
class Column:
    key: str
    header: str  # table heading
    label: str  # name in the Settings check list
    width: int | None  # None = takes the remaining width


# Every column the table can show, in display order. Settings picks which.
COLUMNS: tuple[Column, ...] = (
    Column("time", "Time", "Time (UTC)", 70),
    Column("band", "Band", "Band", 60),
    Column("freq", "Freq", "Frequency", 85),
    Column("dx_call", "DX Call", "DX Call", 130),
    Column("dxcc", "DXCC", "DXCC prefix", 60),
    Column("country", "Country", "Country name", 160),
    Column("dx_state", "St", "DX state / province", 40),
    Column("dx_cq", "CQ", "DX CQ zone", 40),
    Column("dx_itu", "ITU", "DX ITU zone", 40),
    Column("dx_grid", "Grid", "DX grid", 60),
    Column("deg", "Deg", "Deg (azimuth from my grid)", 50),
    Column("dist", "Dist", "Distance (mi or km)", 70),
    Column("mode", "Mode", "Mode", 60),
    Column("spotter", "Spotter", "Spotter", 115),
    Column("spotter_state", "Sp St", "Spotter state", 50),
    Column("spotter_grid", "Sp Grid", "Spotter grid", 70),
    Column("node", "Node", "Cluster node", 105),
    Column("alerts", "Alerts", "Alerts (names of matching alerts)", 140),
    Column("comment", "Comment", "Comment", None),
    Column("block", "", "Block button (call, spotter, node)", 36),
)
BY_KEY = {c.key: c for c in COLUMNS}
DEFAULT_COLUMNS = ["time", "band", "freq", "dx_call", "dxcc", "dx_grid", "deg", "dist", "spotter", "alerts",
                   "comment"]
DELETE_W = 36


def fmt_freq(f: float) -> str:
    return f"{f:.0f}" if abs(f - round(f)) < 0.05 else f"{f:.1f}"


def _label(title: str, tag: str, color, tip: str) -> ft.Control:
    """Row label with a coloured tag below it: (local) yellow, (server) red."""
    return ft.Container(ft.Column([ft.Text(title, weight=ft.FontWeight.BOLD),
                                   ft.Text(tag, size=12, color=color)], spacing=0),
                        width=82, tooltip=tip)


class LiveSpots:
    def __init__(self, ctl: Controller, send_command: Callable[[str], None], on_triggers_changed: Callable[[], None],
                 columns: list[str] | None = None, distance_unit: str = "mi",
                 history: list[str] | None = None, on_command: Callable[[str], list[str]] | None = None,
                 on_block: Callable[[str, str], None] | None = None,
                 hidden_bands: list[str] | None = None,
                 on_bands: Callable[[list[str]], None] | None = None):
        self.ctl = ctl
        self.on_command = on_command  # remembers a sent command, returns the new history
        self.on_block = on_block  # (kind, value): add to the block list
        self.on_bands = on_bands  # (unticked bands): saves the band filter
        self.columns: list[Column] = []
        self.distance_unit = distance_unit
        # click-to-sort: None = newest first (with fresh highlights pinned on top)
        self.sort_key: str | None = None
        self.sort_desc = False
        # spot key -> (look, row control). A row is only rebuilt when its look
        # changes, so a click on its delete button isn't lost to a redraw.
        self._rows: dict[int, tuple[tuple, ft.Control]] = {}
        # band -> text colour for that band's rows (Settings > Band colours)
        self.band_text: dict[str, str] = {}
        self.send_command = send_command
        self.on_triggers_changed = on_triggers_changed

        # --- filter row
        self.search = ft.TextField(hint_text="Call / DXCC / country", width=220, dense=True,
                                   on_change=self._on_search)
        self.matched_btn = ft.Chip(label=ft.Text("Highlighted only"), selected=False, on_select=self._on_matched)
        self.lotw_btn = ft.Chip(label=ft.Text("LoTW only"), selected=False, on_select=self._on_lotw)
        filter_row = ft.Row(
            [_label("Filters", "(local)", ft.Colors.TERTIARY,
                    "These only change what this app shows. The cluster still sends every spot."),
             self.search, self.matched_btn, self.lotw_btn,
             ft.TextButton(content=ft.Text("Reset Filters"), on_click=self._on_reset)],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- command row + trigger chips
        self.command = ft.TextField(hint_text="Cluster Command", width=400, dense=True, on_submit=self._on_send)
        self.history_btn = ft.PopupMenuButton(icon=ft.Icons.ARROW_DROP_DOWN, tooltip="Last 10 commands")
        self._set_history(history or [])
        self.chips = ft.Row(spacing=6, wrap=True)
        self._build_chips()
        command_row = ft.Row(
            [_label("Command", "(server)", ft.Colors.ERROR,
                    "Sent to the cluster node. Filters set here (SET/FILTER ...) change what the server sends."),
             ft.Row([self.command, self.history_btn], spacing=0, tight=True),
             ft.IconButton(icon=ft.Icons.HELP_OUTLINE, tooltip="Cluster command help", on_click=self._help),
             ft.TextButton(content=ft.Text("Send"), on_click=self._on_send),
             ft.Container(width=12), self.chips],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- table
        self.header_row = ft.Row(spacing=0)
        header = ft.Container(self.header_row, padding=ft.Padding(left=10, right=10, top=6, bottom=6))
        self.set_columns(columns or DEFAULT_COLUMNS, distance_unit)
        self.list = ft.ListView(expand=True, spacing=0, item_extent=32)
        table = ft.Column([header, ft.Divider(height=1, color=DIVIDER), self.list], spacing=0, expand=True)

        # --- band panel
        hidden = set(hidden_bands or [])
        self.band_boxes = {b: ft.Checkbox(label=b, value=b not in hidden, on_change=self._on_band) for b in ALL_BANDS}
        self.ctl.bands = {b for b in ALL_BANDS if b not in hidden}
        panel = ft.Container(
            ft.Column(
                [ft.Column([ft.Text("Bands", weight=ft.FontWeight.BOLD),
                            ft.Text("(local filter)", size=12, color=ft.Colors.TERTIARY)],
                           spacing=0, tooltip="Hides spots in this app only. The cluster still sends them; "
                                              "use cluster commands (the ? by Send) to filter at the server."),
                 ft.TextButton(content=ft.Text("All"), on_click=lambda e: self._set_all_bands(True)),
                 ft.TextButton(content=ft.Text("None"), on_click=lambda e: self._set_all_bands(False)),
                 *self.band_boxes.values()],
                spacing=2, scroll=ft.ScrollMode.AUTO),
            width=130, padding=12, border_radius=8,
            bgcolor=ft.Colors.with_opacity(0.06, ft.Colors.ON_SURFACE))

        self.control = ft.Column(
            [filter_row, command_row, ft.Divider(height=1, color=DIVIDER),
             ft.Row([table, panel], expand=True, vertical_alignment=ft.CrossAxisAlignment.START)],
            spacing=10, expand=True)

    # ------------------------------------------------------------ table

    @staticmethod
    def _cell(content, width):
        return ft.Container(content, width=width, expand=width is None)

    def set_columns(self, keys: list[str], distance_unit: str | None = None) -> None:
        """Show these columns, in this order (unknown keys ignored)."""
        if distance_unit:
            self.distance_unit = distance_unit
        keys = columns_mod.clean(list(keys), [c.key for c in COLUMNS])
        self.columns = [BY_KEY[k] for k in keys] or [BY_KEY["dx_call"]]
        if self.sort_key not in {c.key for c in self.columns}:
            self.sort_key = None
        self._draw_header()
        self.ctl.dirty = True

    def _draw_header(self) -> None:
        heads = []
        for c in self.columns:
            title = self.distance_unit if c.key == "dist" else c.header
            parts = [ft.Text(title, weight=ft.FontWeight.BOLD,
                             color=ft.Colors.PRIMARY if c.key == self.sort_key else None)]
            if c.key == self.sort_key:
                parts.append(ft.Icon(ft.Icons.ARROW_DROP_DOWN if self.sort_desc else ft.Icons.ARROW_DROP_UP,
                                     size=18, color=ft.Colors.PRIMARY))
            if c.key == "block":
                heads.append(self._cell(ft.Text(""), c.width))  # a button column: nothing to sort
                continue
            head = ft.Container(ft.Row(parts, spacing=0, tight=True), on_click=lambda e, k=c.key: self._sort_click(k),
                                tooltip="Click to sort")
            heads.append(self._cell(head, c.width))
        self.header_row.controls = heads + [self._cell(ft.Text(""), DELETE_W)]

    # ------------------------------------------------------------ sorting

    def _sort_click(self, key: str) -> None:
        self.sort_key, self.sort_desc = sorting.next_state(self.sort_key, self.sort_desc, key)
        self._draw_header()
        self.ctl.dirty = True
        self.refresh()

    def sorted_rows(self, rows: list[SpotRow]) -> list[SpotRow]:
        return sorting.sort_rows(rows, self.sort_key, self.sort_desc, self._value)

    def _value(self, key: str, r: SpotRow) -> str:
        s = r.spot
        if key == "time":
            return f"{s.time:%H%M}Z"
        if key == "alerts":
            names = {t.id: t.name for t in self.ctl.triggers}
            return ", ".join(names.get(h, h) for h in r.hits)
        if key == "band":
            return s.band or ""
        if key == "freq":
            return fmt_freq(s.freq_khz)
        if key == "dxcc":
            return r.prefix
        if key == "country":
            return r.country
        if key == "dx_state":
            return s.dx_state or ""
        if key == "dx_cq":
            return str(s.dx_cq or "")
        if key == "dx_itu":
            return str(s.dx_itu or "")
        if key == "dx_grid":
            return s.dx_grid or ""
        if key == "deg":
            return f"{r.deg:.0f}" if r.deg is not None else ""
        if key == "dist":
            if r.km is None:
                return ""
            return f"{r.km:.0f}" if self.distance_unit == "km" else f"{r.km / KM_PER_MILE:.0f}"
        if key == "mode":
            return s.mode or ""
        if key == "spotter":
            return s.spotter + ("-#" if s.source == "rbn" else "")
        if key == "spotter_state":
            return s.spotter_state or ""
        if key == "spotter_grid":
            return s.spotter_grid or ""
        if key == "node":
            return s.node or ""
        if key == "comment":
            return s.comment
        return ""

    def set_band_colors(self, band_text: dict[str, str]) -> None:
        """Text colour per band (already picked for the current theme)."""
        self.band_text = dict(band_text)
        self._rows = {}
        self.ctl.dirty = True

    def _highlight_key(self) -> str:
        """The one cell that carries an alert's colour: the Alerts column, or
        the DX call if Alerts isn't shown."""
        keys = [c.key for c in self.columns]
        return "alerts" if "alerts" in keys else "dx_call"

    def _block_button(self, sp) -> ft.Control:
        items = [ft.PopupMenuItem(content=ft.Text(f"Block DX call {sp.dx_call}"),
                                  on_click=lambda e, v=sp.dx_call: self._block("calls", v)),
                 ft.PopupMenuItem(content=ft.Text(f"Block spotter {sp.spotter}"),
                                  on_click=lambda e, v=sp.spotter: self._block("spotters", v))]
        if sp.node:
            items.append(ft.PopupMenuItem(content=ft.Text(f"Block node {sp.node}"),
                                          on_click=lambda e, v=sp.node: self._block("nodes", v)))
        return ft.PopupMenuButton(icon=ft.Icons.BLOCK, icon_size=16, tooltip="Block...", items=items,
                                  icon_color=ft.Colors.OUTLINE)

    def _row(self, r: SpotRow) -> ft.Control:
        s = r.spot
        tc = self.band_text.get(s.band or "")  # band colour, or the normal text colour
        bold = ft.FontWeight.BOLD if r.bold else None
        hl_key = self._highlight_key() if r.color else None

        def t(v, weight=None, tooltip=None, color=None):
            return ft.Text(v, color=color or tc, weight=weight, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
                           tooltip=tooltip)

        cells = []
        for c in self.columns:
            if c.key == "block":
                cells.append(self._cell(self._block_button(s), c.width))
                continue
            if c.key == hl_key:
                # only this cell is filled with the alert's colour
                on = r.text_color
                if c.key == "dx_call":
                    mark = ft.Text("+", color=on, weight=ft.FontWeight.BOLD) if r.lotw else None
                    inner = ft.Row([ft.Container(mark, width=12), t(s.dx_call, ft.FontWeight.BOLD, color=on)],
                                   spacing=2, tight=True)
                else:
                    inner = t(self._value(c.key, r), ft.FontWeight.BOLD, color=on)
                cells.append(ft.Container(inner, width=c.width, expand=c.width is None, bgcolor=r.color,
                                          border_radius=4, padding=ft.Padding(6, 0, 6, 0),
                                          alignment=ft.Alignment.CENTER_LEFT, height=26))
                continue
            if c.key == "dx_call":
                # the LoTW "+" sits in a slot of its own, kept empty for non-LoTW
                # calls, so every call starts in the same place
                mark = ft.Text("+", color=GREEN if r.lotw == "active" else ORANGE,
                               weight=ft.FontWeight.BOLD) if r.lotw else None
                cell = ft.Row([ft.Container(mark, width=12), t(s.dx_call, bold)], spacing=2, tight=True)
            elif c.key == "dxcc":
                cell = t(r.prefix, bold, tooltip=r.country or None)
            else:
                cell = t(self._value(c.key, r), bold)
            cells.append(self._cell(cell, c.width))
        cells.append(self._cell(ft.IconButton(
            icon=ft.Icons.CLOSE, icon_size=16, tooltip="Delete spot",
            icon_color=ft.Colors.RED_400,
            on_click=lambda e, k=r.key: self._delete(k)), DELETE_W))
        tip = ", ".join(r.hits) if r.hits else None
        return ft.Container(
            ft.Row(cells, spacing=0),
            height=32, tooltip=tip,
            padding=ft.Padding(left=10, right=10, top=0, bottom=0),
            border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))

    def refresh(self) -> bool:
        """Rebuild the table if anything changed. Returns True if it did."""
        if not self.ctl.dirty:
            return False
        self.ctl.dirty = False
        rows = self.sorted_rows(self.ctl.visible_rows())
        layout = (tuple(c.key for c in self.columns), self.distance_unit, tuple(sorted(self.band_text.items())))
        cache, controls = {}, []
        for r in rows:
            look = (layout, r.color, r.text_color, r.bold, r.lotw, r.hits, r.prefix, r.country, r.deg, r.km)
            old = self._rows.get(r.key)
            ctrl = old[1] if old and old[0] == look else self._row(r)
            cache[r.key] = (look, ctrl)
            controls.append(ctrl)
        self._rows = cache
        self.list.controls = controls
        return True

    # ------------------------------------------------------------ chips

    def _build_chips(self) -> None:
        """Colour key: one label per trigger that is on. Labels, not switches;
        FFMA and VUCC are turned on and off in Settings."""
        tips = {"watch": "Watch list call", "voice": "Watch list call with voice",
                "challenge": "Needed band for DXCC Challenge", "ffma": "Needed FFMA grid",
                "vucc": "Needed 6m grid (VUCC)"}
        self.chips.controls = []
        for trig in self.ctl.triggers:
            color = Controller.trigger_color(trig)
            # built-ins only: Voice has no colour, and the user's own alerts (could
            # be 20+) are named in the Alerts column instead
            if not trig.enabled or not color or trig.id.startswith("user-"):
                continue
            self.chips.controls.append(ft.Container(
                ft.Text(trig.name, size=12, weight=ft.FontWeight.BOLD,
                        color="#000000" if _light(color) else "#FFFFFF"),
                bgcolor=color, border_radius=6, padding=ft.Padding(12, 5, 12, 5),
                tooltip=tips.get(trig.id, trig.name)))

    def rebuild_chips(self) -> None:
        self._build_chips()

    # ------------------------------------------------------------ events

    def _on_search(self, e):
        self.ctl.search = (e.control.value or "").strip()
        self.ctl.dirty = True

    def _on_matched(self, e):
        self.ctl.matched_only = bool(e.control.selected)
        self.ctl.dirty = True

    def _on_lotw(self, e):
        self.ctl.lotw_only = bool(e.control.selected)
        self.ctl.dirty = True

    def _on_reset(self, e):
        self.ctl.reset_filters()
        self.search.value = ""
        self.matched_btn.selected = self.lotw_btn.selected = False
        for cb in self.band_boxes.values():
            cb.value = True
        self._save_bands()

    def _on_band(self, e):
        self.ctl.bands = {b for b, cb in self.band_boxes.items() if cb.value}
        self.ctl.dirty = True
        self._save_bands()

    def _save_bands(self) -> None:
        if self.on_bands is not None:
            self.on_bands([b for b, cb in self.band_boxes.items() if not cb.value])

    def _set_all_bands(self, on: bool):
        for cb in self.band_boxes.values():
            cb.value = on
        self._on_band(None)

    def _on_send(self, e):
        cmd = (self.command.value or "").strip()
        if cmd:
            self.send_command(cmd)
            self.command.value = ""
            if self.on_command is not None:
                self._set_history(self.on_command(cmd))

    def _set_history(self, history: list[str]) -> None:
        items = [ft.PopupMenuItem(content=ft.Text(c, font_family="Consolas"),
                                  on_click=lambda e, c=c: self._pick_command(c)) for c in history]
        self.history_btn.items = items or [ft.PopupMenuItem(content=ft.Text("No commands yet"), disabled=True)]

    def _help(self, e) -> None:
        from . import command_help
        command_help.show(e.page, lambda c: e.page.run_task(self._pick_command, c))

    async def _pick_command(self, cmd: str) -> None:
        """Put a remembered command in the box; Enter or Send sends it."""
        self.command.value = cmd
        self.command.update()
        await self.command.focus()

    def _delete(self, key: int):
        self.ctl.delete(key)

    def _block(self, kind: str, value: str) -> None:
        if self.on_block is not None:
            self.on_block(kind, value)


def _light(hex_color: str) -> bool:
    if not hex_color.startswith("#") or len(hex_color) != 7:
        return False
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return (0.299 * r + 0.587 * g + 0.114 * b) > 150
