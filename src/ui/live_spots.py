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
from app.spot_command import spot_command
from app.controller import ALL_BANDS, Controller, SpotRow, alert_label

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
    Column("alerts", "Alerts", "Alerts (names of matching alerts)", 180),
    Column("comment", "Comment", "Comment", None),
    Column("block", "", "Block button (call, spotter, node)", 36),
)
BY_KEY = {c.key: c for c in COLUMNS}
DEFAULT_COLUMNS = ["time", "band", "freq", "dx_call", "dxcc", "dx_grid", "deg", "dist", "spotter", "alerts",
                   "comment"]
DELETE_W = 36
MIN_W, MAX_W = 30, 600  # how narrow / wide a dragged column can go
HANDLE_W = 8  # the drag handle at a heading's right edge


def fmt_freq(f: float) -> str:
    return f"{f:.0f}" if abs(f - round(f)) < 0.05 else f"{f:.1f}"


def _label(title: str, tag: str, color, tip: str) -> ft.Control:
    """Row label with a coloured tag below it: (local) yellow, (server) red."""
    return ft.Container(ft.Column([ft.Text(title, weight=ft.FontWeight.BOLD),
                                   ft.Text(tag, size=12, color=color)], spacing=0),
                        width=82, tooltip=tip)



CHIP_ORDER = ("atno", "challenge", "watch", "ffma", "vucc")  # the colour key, left to right

HIDDEN_ALERTS = {"voice"}  # matched, but not named in the Alerts column
FILL_GAP = 8  # space between a coloured Call / Alerts box and the next column

class LiveSpots:
    def __init__(self, ctl: Controller, send_command: Callable[[str], None], on_triggers_changed: Callable[[], None],
                 columns: list[str] | None = None, distance_unit: str = "mi",
                 history: list[str] | None = None, on_command: Callable[[str], list[str]] | None = None,
                 on_block: Callable[[str, str], None] | None = None,
                 hidden_bands: list[str] | None = None,
                 node_off: set[str] | None = None,
                 callsign: str = "", beta: bool = False,
                 on_mute: Callable[[bool], None] | None = None,
                 on_bands: Callable[[list[str]], None] | None = None,
                 widths: dict | None = None,
                 on_widths: Callable[[dict], None] | None = None):
        self.ctl = ctl
        # column widths you've dragged ({key: px}); the rest use the defaults
        self.widths = {k: int(v) for k, v in (widths or {}).items()
                       if k in BY_KEY and BY_KEY[k].width and isinstance(v, (int, float))}
        self.on_widths = on_widths  # saves them
        self._head_cells: dict[str, ft.Container] = {}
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
             self.search,
             ft.IconButton(icon=ft.Icons.CLOSE, icon_size=16, tooltip="Clear the search", on_click=self._clear_search),
             self.matched_btn, self.lotw_btn],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- command row + trigger chips
        from .command_bar import CommandBar
        self.command_bar = CommandBar(send_command, history, on_command)
        self.chips = ft.Row(spacing=6, wrap=True)
        self._build_chips()
        # your callsign (and BETA while the app is in beta), big
        self.call_text = ft.Text("", size=26, weight=ft.FontWeight.BOLD, color=ft.Colors.PRIMARY,
                                 tooltip="Your callsign (Settings)")
        self.set_callsign(callsign)
        beta_badge = ft.Container(ft.Text("BETA", size=18, weight=ft.FontWeight.BOLD, color="#000000"),
                                  bgcolor="#FFB300", border_radius=6, padding=ft.Padding(10, 2, 10, 2),
                                  tooltip="This is a beta version: please report anything odd", visible=beta)
        # --- send a spot (top), cluster command (bottom of the page)
        self.spot_freq = ft.TextField(hint_text="Freq kHz", width=120, dense=True, on_submit=self._send_spot)
        self.spot_call = ft.TextField(hint_text="DX call", width=130, dense=True, on_submit=self._send_spot,
                                      capitalization=ft.TextCapitalization.CHARACTERS)
        self.spot_comment = ft.TextField(hint_text="Comment (optional)", width=260, dense=True, on_submit=self._send_spot)
        self.spot_note = ft.Text("", size=12, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        spot_row = ft.Row(
            [_label("Spot", "(server)", ft.Colors.ERROR,
                    "Sends a spot to the cluster (DX <freq> <call> <comment>): everyone on the network sees it."),
             self.spot_freq, self.spot_call, self.spot_comment,
             ft.Button(content=ft.Text("Spot"), icon=ft.Icons.CAMPAIGN, on_click=self._send_spot,
                       tooltip="Send this spot to the cluster"),
             ft.Container(self.spot_note, width=190)],  # fixed, so a long message can't push the rest off
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        # Mute (for when you're on the phone), above the colour chips
        self.on_mute = on_mute
        self.muted = False
        self.mute_btn = ft.Container(on_click=self._toggle_mute, ink=True, border_radius=6,
                                     padding=ft.Padding(10, 5, 12, 5))
        self._draw_mute()
        # callsign and BETA: the app puts these at the right end of the tab bar,
        # so they show on every tab
        self.call_badge = ft.Row([self.call_text, beta_badge], spacing=10,
                                 vertical_alignment=ft.CrossAxisAlignment.CENTER)
        command_row = ft.Row(
            [_label("Command", "(server)", ft.Colors.ERROR,
                    "Sent to the cluster node. Filters set here (SET/FILTER ...) change what the server sends."),
             *self.command_bar.controls],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- table
        self.header_row = ft.Row(spacing=0)
        header = ft.Container(self.header_row, padding=ft.Padding(left=10, right=10, top=6, bottom=6))
        self.set_columns(columns or DEFAULT_COLUMNS, distance_unit)
        self.list = ft.ListView(expand=True, spacing=0, item_extent=32)
        table = ft.Column([header, ft.Divider(height=1, color=DIVIDER), self.list], spacing=0, expand=True)

        # --- band panel
        hidden = set(hidden_bands or [])
        # each band: a tick box (show / hide it, saved) and its name (click: only that band, until clicked again)
        self.band_boxes = {b: ft.Checkbox(value=b not in hidden, on_change=self._on_band) for b in ALL_BANDS}
        self.solo: str | None = None
        self.band_names = {b: ft.Container(ft.Text(b, size=14), padding=ft.Padding(6, 2, 6, 2), border_radius=6,
                                           on_click=self._solo_click(b), ink=True, width=50,
                                           tooltip=f"Show only {b} (click again for all your bands)")
                           for b in ALL_BANDS}
        self.band_rows = {b: ft.Row([self.band_boxes[b], self.band_names[b]], spacing=0, tight=True,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER) for b in ALL_BANDS}
        self.node_off: set[str] = set()  # bands the cluster node sends nothing on: not shown at all
        self.set_node_off(node_off or set())
        panel = ft.Container(
            ft.Column(
                [ft.Column([ft.Text("Bands", weight=ft.FontWeight.BOLD),
                            ft.Text("(local filter)", size=12, color=ft.Colors.TERTIARY)],
                           spacing=0, tooltip="Hides spots in this app only. The cluster still sends them; "
                                              "use cluster commands (the ? by Send) to filter at the server."),
                 ft.Row([ft.TextButton(content=ft.Text("All"), on_click=lambda e: self._set_all_bands(True),
                                       style=ft.ButtonStyle(padding=ft.Padding(2, 0, 2, 0)), width=38),
                         ft.TextButton(content=ft.Text("None"), on_click=lambda e: self._set_all_bands(False),
                                       style=ft.ButtonStyle(padding=ft.Padding(2, 0, 2, 0)), width=58)],
                        spacing=0, tight=True),
                 *self.band_rows.values()],
                spacing=0, scroll=ft.ScrollMode.AUTO),
            width=110, padding=ft.Padding(6, 10, 4, 10), border_radius=8,
            bgcolor=ft.Colors.with_opacity(0.06, ft.Colors.ON_SURFACE))

        top = ft.Row([ft.Column([filter_row, spot_row], spacing=10),
                      ft.Column([self.mute_btn, self.chips], spacing=8, tight=True)],
                     spacing=10, vertical_alignment=ft.CrossAxisAlignment.END)
        self.control = ft.Column(
            [top, ft.Divider(height=1, color=DIVIDER),
             ft.Row([table, panel], expand=True, vertical_alignment=ft.CrossAxisAlignment.START),
             ft.Divider(height=1, color=DIVIDER), command_row],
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
                                tooltip="Click to sort", expand=True)
            if c.width is None:  # Comment takes what's left: nothing to drag
                heads.append(self._cell(head, None))
                continue
            handle = ft.GestureDetector(
                content=ft.Container(ft.Container(width=2, height=18, bgcolor=DIVIDER, border_radius=1),
                                     width=HANDLE_W, alignment=ft.Alignment.CENTER),
                mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT,
                on_horizontal_drag_update=lambda e, k=c.key: self._drag(k, e),
                on_horizontal_drag_end=lambda e: self._drag_end(),
                on_double_tap=lambda e, k=c.key: self._reset_width(k))
            cell = ft.Container(ft.Row([head, ft.Container(handle, tooltip="Drag to resize; double-click for the usual width")],
                                       spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                                width=self._w(c))
            self._head_cells[c.key] = cell
            heads.append(cell)
        self.header_row.controls = heads + [self._cell(ft.Text(""), DELETE_W)]

    # ------------------------------------------------------------ column widths

    def _w(self, c: Column) -> int | None:
        return self.widths.get(c.key, c.width) if c.width else None

    def _drag(self, key: str, e) -> None:
        """While dragging, only the heading moves (redrawing every row on each
        mouse move would be slow); the rows follow when you let go."""
        dx = e.primary_delta if e.primary_delta is not None else (e.local_delta.x if e.local_delta else 0)
        w = max(MIN_W, min(MAX_W, int(self.widths.get(key, BY_KEY[key].width) + dx)))
        self.widths[key] = w
        cell = self._head_cells.get(key)
        if cell is not None:
            cell.width = w
            cell.update()

    def _drag_end(self) -> None:
        self.ctl.dirty = True  # redraw the rows at the new widths
        if self.on_widths:
            self.on_widths(dict(self.widths))

    def _reset_width(self, key: str) -> None:
        self.widths.pop(key, None)
        self._draw_header()
        self.header_row.update()
        self._drag_end()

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
            # Voice isn't listed: it only says the call is spoken, and Watch already names it
            return ", ".join(alert_label(h, names.get(h, h), s) for h in r.hits if h not in HIDDEN_ALERTS)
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

    def _row(self, r: SpotRow, last_pinned: bool = False, repeat: bool = False) -> ft.Control:
        """repeat: an older spot of a station pinned above (same call and band):
        drawn like an ordinary spot, so the highlight is only shown once."""
        s = r.spot
        tc = self.band_text.get(s.band or "")  # band colour, or the normal text colour
        bold = ft.FontWeight.BOLD if r.bold and not repeat else None
        # an alert's colour fills the DX call and the Alerts cell (when shown)
        hl_keys = {"dx_call", "alerts"} if r.color and not repeat else set()

        def t(v, weight=None, tooltip=None, color=None):
            return ft.Text(v, color=color or tc, weight=weight, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
                           tooltip=tooltip)

        cells = []
        for c in self.columns:
            if c.key == "block":
                cells.append(self._cell(self._block_button(s), self._w(c)))
                continue
            if c.key in hl_keys:
                # only this cell is filled with the alert's colour
                on = r.text_color
                if c.key == "dx_call":
                    # in the coloured box the call starts at the box's edge unless it has
                    # the LoTW "+" (an empty slot there looked like spaces before the call)
                    call = t(s.dx_call, ft.FontWeight.BOLD, color=on)
                    inner = (ft.Row([ft.Container(ft.Text("+", color=on, weight=ft.FontWeight.BOLD), width=12), call],
                                    spacing=2, tight=True) if r.lotw else call)
                else:  # all of it on hover, when it's too long for the cell
                    text = self._value(c.key, r)
                    inner = t(text, ft.FontWeight.BOLD, color=on, tooltip=text if "," in text else None)
                # a gap after the coloured box, so it doesn't run into the next column
                box = ft.Container(inner, width=self._w(c) - FILL_GAP if c.width else None, bgcolor=r.color,
                                   border_radius=4, padding=ft.Padding(6, 0, 6, 0),
                                   alignment=ft.Alignment.CENTER_LEFT, height=26)
                cells.append(ft.Container(box, width=self._w(c), expand=c.width is None,
                                          padding=ft.Padding(0, 0, FILL_GAP, 0)))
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
            cells.append(self._cell(cell, self._w(c)))
        cells.append(self._cell(ft.IconButton(
            icon=ft.Icons.CLOSE, icon_size=16, tooltip="Delete spot",
            icon_color=ft.Colors.RED_400,
            on_click=lambda e, k=r.key: self._delete(k)), DELETE_W))
        tip = ", ".join(r.hits) if r.hits else None
        return ft.Container(
            ft.Row(cells, spacing=0),
            height=32, tooltip=tip,
            padding=ft.Padding(left=10, right=10, top=0, bottom=0),
            # a heavier line under the last pinned highlight, where the scrolling spots start
            border=ft.Border(bottom=ft.BorderSide(3, ft.Colors.ON_SURFACE_VARIANT) if last_pinned
                             else ft.BorderSide(1, DIVIDER)))

    def refresh(self) -> bool:
        """Rebuild the table if anything changed. Returns True if it did."""
        if not self.ctl.dirty:
            return False
        self.ctl.dirty = False
        rows = self.sorted_rows(self.ctl.visible_rows())
        layout = (tuple(c.key for c in self.columns), self.distance_unit, tuple(sorted(self.band_text.items())),
                  tuple(sorted(self.widths.items())))  # a dragged column redraws the rows
        pinned = {p.key for p in self.ctl.pinned}
        pinned_stations = {(p.spot.dx_call, p.spot.band) for p in self.ctl.pinned}
        cache, controls = {}, []
        for i, r in enumerate(rows):
            # the last row of the pinned block (a following row that isn't pinned)
            last_pinned = r.key in pinned and i + 1 < len(rows) and rows[i + 1].key not in pinned
            repeat = r.key not in pinned and (r.spot.dx_call, r.spot.band) in pinned_stations
            look = (layout, r.color, r.text_color, r.bold, r.lotw, r.hits, r.prefix, r.country, r.deg, r.km,
                    last_pinned, repeat)
            old = self._rows.get(r.key)
            ctrl = old[1] if old and old[0] == look else self._row(r, last_pinned, repeat)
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
                "atno": "ATNO: entity not confirmed on any band or mode\n"
                        "ATNO CW / SSB / DIGI: entity you still need confirmed on that mode\n"
                        "- W after it: worked, not confirmed (from your ADIF import)",
                "challenge": "Needed band for DXCC Challenge", "ffma": "Needed FFMA grid",
                "vucc": "Needed 6m grid (VUCC)"}
        self.chips.controls = []
        # display order only; which colour wins on a row is still the triggers' order
        order = {i: n for n, i in enumerate(CHIP_ORDER)}
        for trig in sorted(self.ctl.triggers, key=lambda t: order.get(t.id, len(order))):
            color = Controller.trigger_color(trig)
            # built-ins only: Voice has no colour, and the user's own alerts (could
            # be 20+) are named in the Alerts column instead
            if not trig.enabled or not color or trig.id.startswith("user-"):
                continue
            if trig.id == "atno_mode":  # same red as ATNO: one chip covers both
                continue
            self.chips.controls.append(ft.Container(
                ft.Text(trig.name, size=12, weight=ft.FontWeight.BOLD,
                        color="#000000" if _light(color) else "#FFFFFF"),
                bgcolor=color, border_radius=6, padding=ft.Padding(10, 5, 10, 5),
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

    def _draw_mute(self) -> None:
        if self.muted:
            icon, text, bg, fg = ft.Icons.VOLUME_OFF, "Voice muted", "#C62828", "#FFFFFF"
            tip = "Voice alarms are muted. Click to turn them back on."
        else:
            icon, text, bg, fg = ft.Icons.VOLUME_UP, "Voice on", ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE), None
            tip = "Click to mute the voice alarms (for when you're on the phone)"
        self.mute_btn.content = ft.Row([ft.Icon(icon, size=18, color=fg),
                                        ft.Text(text, size=12, weight=ft.FontWeight.BOLD, color=fg)],
                                       spacing=6, tight=True)
        self.mute_btn.bgcolor, self.mute_btn.tooltip = bg, tip

    def _toggle_mute(self, e) -> None:
        self.muted = not self.muted
        self._draw_mute()
        if self.on_mute:
            self.on_mute(self.muted)
        self.mute_btn.update()

    def _clear_search(self, e):
        self.search.value = ""
        self.ctl.search = ""
        self.ctl.dirty = True

    def _on_band(self, e):
        self._apply_bands()
        self._save_bands()

    def _apply_bands(self) -> None:
        ticked = {b for b, cb in self.band_boxes.items() if cb.value and b not in self.node_off}
        if self.solo and self.solo not in self.node_off:
            self.ctl.bands = {self.solo}  # just that band, spots and highlights, until its name is clicked again
        else:
            self.solo = None
            self.ctl.bands = ticked
        for b, name in self.band_names.items():
            on = b == self.solo
            name.bgcolor = ft.Colors.PRIMARY if on else None
            name.content.color = ft.Colors.ON_PRIMARY if on else None
            name.content.weight = ft.FontWeight.BOLD if on else None
        self.ctl.dirty = True

    def _solo_click(self, band: str):
        def click(e):
            self.solo = None if self.solo == band else band
            self._apply_bands()
            e.page.update()
        return click

    def _send_spot(self, e) -> None:
        """DX <freq kHz> <call> <comment>, after a quick check of the fields."""
        cmd, problem = spot_command(self.spot_freq.value, self.spot_call.value, self.spot_comment.value)
        if problem:
            self.spot_note.value, self.spot_note.color = problem, ft.Colors.ERROR
            self.spot_note.tooltip = problem
        else:
            self.send_command(cmd)
            self.spot_note.value, self.spot_note.color = f"Sent: {cmd}", ft.Colors.SECONDARY
            self.spot_note.tooltip = cmd
            self.spot_freq.value = self.spot_call.value = self.spot_comment.value = ""
        e.page.update()

    def set_callsign(self, callsign: str) -> None:
        """Show the callsign you log in to the node with, SSID included
        (N4LR-22): the node keeps its settings per SSID."""
        self.call_text.value = (callsign or "").strip().upper()

    def set_node_off(self, bands: set[str]) -> None:
        """Bands the cluster node doesn't send (Settings > Cluster node): their
        tick boxes are hidden, and so are any of their spots."""
        self.node_off = set(bands)
        for b, row in self.band_rows.items():
            row.visible = b not in self.node_off
        self._apply_bands()

    def _save_bands(self) -> None:
        if self.on_bands is not None:
            self.on_bands([b for b, cb in self.band_boxes.items() if not cb.value])

    def _set_all_bands(self, on: bool):
        self.solo = None  # All / None: back to the tick boxes
        for cb in self.band_boxes.values():
            cb.value = on
        self._on_band(None)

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
