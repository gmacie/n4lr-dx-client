"""Live Spots tab: filter row, command row with trigger chips, spot table,
band panel. Same layout as the old app.

The table is a ListView of plain Rows (not a DataTable): much cheaper to
rebuild, and it's only rebuilt on the refresh timer when something changed.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

from app.controller import ALL_BANDS, Controller, SpotRow

GREEN = ft.Colors.GREEN
ORANGE = ft.Colors.ORANGE
DIVIDER = ft.Colors.with_opacity(0.15, ft.Colors.ON_SURFACE)

# (header, width); None = take the rest
COLUMNS = [("Time", 90), ("Band", 80), ("Freq", 95), ("Call", 140), ("DXCC", 80),
           ("Grid", 80), ("Spotter", 140), ("Comment", None), ("", 36)]


def fmt_freq(f: float) -> str:
    return f"{f:.0f}" if abs(f - round(f)) < 0.05 else f"{f:.1f}"


class LiveSpots:
    def __init__(self, ctl: Controller, send_command: Callable[[str], None], on_triggers_changed: Callable[[], None]):
        self.ctl = ctl
        self.send_command = send_command
        self.on_triggers_changed = on_triggers_changed

        # --- filter row
        self.search = ft.TextField(hint_text="Call / DXCC / country", width=220, dense=True,
                                   on_change=self._on_search)
        self.matched_btn = ft.Chip(label=ft.Text("Matched only"), selected=False, on_select=self._on_matched)
        self.lotw_btn = ft.Chip(label=ft.Text("LoTW only"), selected=False, on_select=self._on_lotw)
        filter_row = ft.Row(
            [ft.Text("Filters:", weight=ft.FontWeight.BOLD), self.search, self.matched_btn, self.lotw_btn,
             ft.TextButton(content=ft.Text("Reset Filters"), on_click=self._on_reset)],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- command row + trigger chips
        self.command = ft.TextField(hint_text="Cluster Command", width=400, dense=True, on_submit=self._on_send)
        self.chips = ft.Row(spacing=6, wrap=True)
        self._build_chips()
        command_row = ft.Row(
            [ft.Text("Command:", weight=ft.FontWeight.BOLD), self.command,
             ft.TextButton(content=ft.Text("Send"), on_click=self._on_send),
             ft.Container(width=12), self.chips],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- table
        header = ft.Container(
            ft.Row([self._cell(ft.Text(h, weight=ft.FontWeight.BOLD), w) for h, w in COLUMNS], spacing=0),
            padding=ft.Padding(left=10, right=10, top=6, bottom=6))
        self.list = ft.ListView(expand=True, spacing=0, item_extent=32)
        table = ft.Column([header, ft.Divider(height=1, color=DIVIDER), self.list], spacing=0, expand=True)

        # --- band panel
        self.band_boxes = {b: ft.Checkbox(label=b, value=True, on_change=self._on_band) for b in ALL_BANDS}
        panel = ft.Container(
            ft.Column(
                [ft.Text("Bands:", weight=ft.FontWeight.BOLD),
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

    def _row(self, r: SpotRow) -> ft.Control:
        s = r.spot
        tc = r.text_color
        bold = ft.FontWeight.BOLD if r.bold else None

        def t(v, weight=None):
            return ft.Text(v, color=tc, weight=weight, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)

        call = t(s.dx_call, bold)
        if r.lotw:
            call = ft.Row([ft.Text("+", color=GREEN if r.lotw == "active" else ORANGE, weight=ft.FontWeight.BOLD),
                           call], spacing=2, tight=True)
        cells = [t(f"{s.time:%H%M}Z"), t(s.band or ""), t(fmt_freq(s.freq_khz)), call,
                 ft.Text(r.prefix, color=tc, weight=bold, tooltip=r.country or None),
                 t(s.dx_grid or ""), t(s.spotter), t(s.comment),
                 ft.IconButton(icon=ft.Icons.CLOSE, icon_size=16, tooltip="Delete spot",
                               icon_color=ft.Colors.WHITE if tc == "#FFFFFF" else ft.Colors.RED_400,
                               on_click=lambda e, k=r.key: self._delete(k))]
        tip = ", ".join(r.hits) if r.hits else None
        return ft.Container(
            ft.Row([self._cell(c, w) for c, (_, w) in zip(cells, COLUMNS)], spacing=0),
            bgcolor=r.color, height=32, tooltip=tip,
            padding=ft.Padding(left=10, right=10, top=0, bottom=0),
            border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))

    def refresh(self) -> bool:
        """Rebuild the table if anything changed. Returns True if it did."""
        if not self.ctl.dirty:
            return False
        self.ctl.dirty = False
        self.list.controls = [self._row(r) for r in self.ctl.visible_rows()]
        return True

    # ------------------------------------------------------------ chips

    def _build_chips(self) -> None:
        self.chips.controls = []
        for trig in self.ctl.triggers:
            color = Controller.trigger_color(trig) or ft.Colors.GREY_600
            self.chips.controls.append(ft.Chip(
                label=ft.Text(trig.name, size=12, weight=ft.FontWeight.BOLD,
                              color="#000000" if _light(color) else "#FFFFFF"),
                selected=trig.enabled, show_checkmark=False,
                bgcolor=ft.Colors.with_opacity(0.25, color), selected_color=color,
                tooltip=f"{trig.name}: click to turn {'off' if trig.enabled else 'on'}",
                on_select=lambda e, tid=trig.id: self._toggle(tid, e.control.selected)))

    def _toggle(self, trigger_id: str, on: bool) -> None:
        self.ctl.set_trigger_enabled(trigger_id, on)
        self._build_chips()
        self.on_triggers_changed()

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

    def _on_band(self, e):
        self.ctl.bands = {b for b, cb in self.band_boxes.items() if cb.value}
        self.ctl.dirty = True

    def _set_all_bands(self, on: bool):
        for cb in self.band_boxes.values():
            cb.value = on
        self._on_band(None)

    def _on_send(self, e):
        cmd = (self.command.value or "").strip()
        if cmd:
            self.send_command(cmd)
            self.command.value = ""

    def _delete(self, key: int):
        self.ctl.delete(key)


def _light(hex_color: str) -> bool:
    if not hex_color.startswith("#") or len(hex_color) != 7:
        return False
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return (0.299 * r + 0.587 * g + 0.114 * b) > 150
