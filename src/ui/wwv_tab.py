"""WWV tab: propagation reports from the cluster, like VE7CC's WWV page.

Buttons send SH/WWV/5, /25 or /100; the replies (and the cluster's own
WWV broadcasts every three hours) land in the table, oldest first.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

from services.wwv import WwvLog, WwvReport

CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
COLS = [("Date", 130), ("Hour", 60), ("SFI", 60), ("A", 50), ("K", 50), ("Forecast", None), ("Source", 110)]


def k_color(k: int) -> str | None:
    if k >= 5:
        return ft.Colors.ERROR  # storm
    if k >= 4:
        return ft.Colors.TERTIARY  # active
    return None


class WwvTab:
    def __init__(self, log: WwvLog, send_command: Callable[[str], None]):
        self.log = log
        self.send_command = send_command
        self.list = ft.ListView(expand=True, spacing=0, item_extent=30, auto_scroll=True)
        self.count = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)

        def btn(label, n=None):
            if n is None:
                return ft.Button(content=ft.Text(label), on_click=lambda e: self._clear())
            return ft.Button(content=ft.Text(label), tooltip=f"Send SH/WWV/{n}",
                             on_click=lambda e: self.send_command(f"SH/WWV/{n}"))

        buttons = ft.Row([ft.Text("Show last:", weight=ft.FontWeight.BOLD), btn("5", 5), btn("25", 25),
                          btn("100", 100), ft.Container(width=20), btn("Clear WWV"), ft.Container(width=20),
                          self.count], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        header = ft.Container(
            ft.Row([self._cell(ft.Text(h, weight=ft.FontWeight.BOLD), w) for h, w in COLS], spacing=0),
            padding=ft.Padding(16, 8, 16, 8), bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.ON_SURFACE))
        table = ft.Container(ft.Column([header, self.list], spacing=0, expand=True),
                             border=ft.Border.all(1, DIVIDER), border_radius=6, expand=True)
        self.control = ft.Column([
            ft.Container(buttons, bgcolor=CARD, border_radius=10, padding=12),
            table,
        ], spacing=10, expand=True)
        self.log.dirty = True
        self.refresh()

    @staticmethod
    def _cell(content, width):
        return ft.Container(content, width=width, expand=width is None)

    def _row(self, r: WwvReport) -> ft.Control:
        kc = k_color(r.k)
        vals = [f"{r.day:%d-%b-%Y}", f"{r.hour:02d}Z", str(r.sfi), str(r.a), str(r.k), r.forecast,
                f"<{r.source}>" if r.source else ""]
        cells = []
        for (h, w), v in zip(COLS, vals):
            color = kc if h in ("K", "A") and kc else None
            weight = ft.FontWeight.BOLD if color else None
            cells.append(self._cell(ft.Text(v, color=color, weight=weight, no_wrap=True,
                                            overflow=ft.TextOverflow.ELLIPSIS), w))
        return ft.Container(ft.Row(cells, spacing=0), height=30, padding=ft.Padding(16, 0, 16, 0),
                            border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))

    def refresh(self) -> bool:
        if not self.log.dirty:
            return False
        self.log.dirty = False
        reports = self.log.reports()
        self.list.controls = [self._row(r) for r in reports]
        self.count.value = f"{len(reports)} reports" if reports else "No reports yet: press 25"
        return True

    def _clear(self) -> None:
        self.log.clear()
