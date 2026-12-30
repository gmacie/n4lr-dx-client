"""WWV tab: WWV and WCY propagation reports from the cluster, like VE7CC's WWV page.

A WWV / WCY switch picks which reports show. The buttons send SH/WWV/n or
SH/WCY/n; the replies (and the cluster's own broadcasts) land in the table,
oldest first. The table is light blue, like VE7CC's (a little lighter),
with dark text, in both themes.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

from services.wwv import WcyReport, WwvLog, WwvReport, wcy_word

CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
TABLE_BG = "#E6FBFF"  # light blue, lighter than VE7CC's
HEAD_BG = "#C9F1FA"
INK = "#000000"
LINE = "#A9DCE6"
STORM = "#C62828"
ACTIVE = "#A15C00"

WWV_COLS = [("Date", 130), ("Hour", 60), ("SFI", 60), ("A", 50), ("K", 50), ("Forecast", None), ("Source", 130)]
WCY_COLS = [("Date", 130), ("Hour", 60), ("SFI", 60), ("A", 50), ("K", 50), ("expK", 60), ("R", 60),
            ("SA", 120), ("GMF", 130), ("Aurora", 80), ("Source", None)]


def k_color(k: int) -> str | None:
    if k >= 5:
        return STORM  # storm
    if k >= 4:
        return ACTIVE  # active
    return None


class WwvTab:
    def __init__(self, log: WwvLog, send_command: Callable[[str], None], wcy_log: WwvLog | None = None,
                 command_for: Callable[[str, int], str] | None = None):
        self.logs = {"wwv": log, "wcy": wcy_log if wcy_log is not None else WwvLog()}  # (an empty log is falsy)
        self.mode = "wwv"
        self.send_command = send_command
        # the node's own words for "show the last n" (app.dialects: SH/WWV/5, or sh/wwv 5 on DXSpider)
        self.command_for = command_for or (lambda kind, n: f"SH/{kind.upper()}/{n}")
        self.list = ft.ListView(expand=True, spacing=0, item_extent=30, auto_scroll=True)
        self.count = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)

        def show(n: int):
            return ft.Button(content=ft.Text(str(n)), tooltip=f"Ask the node for its last {n} reports",
                             on_click=lambda e: self.send_command(self.command_for(self.mode, n)))

        self.clear_btn = ft.Button(content=ft.Text("Clear WWV"), on_click=lambda e: self._clear())
        self.which = ft.RadioGroup(value="wwv", on_change=self._on_mode, content=ft.Row([
            ft.Radio(value="wwv", label="WWV"),
            ft.Radio(value="wcy", label="WCY"),
        ], spacing=4))
        which_box = ft.Container(self.which, tooltip="WWV: SFI, A, K and the forecast.\n"
                                 "WCY (from DK0WCY): also expected K, sunspot number R,\n"
                                 "solar activity, geomagnetic field and aurora.")
        buttons = ft.Row([which_box, ft.Container(width=16),
                          ft.Text("Show last:", weight=ft.FontWeight.BOLD), show(5), show(25), show(100),
                          ft.Container(width=20), self.clear_btn, ft.Container(width=20), self.count],
                         vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        self.header = ft.Container(padding=ft.Padding(16, 8, 16, 8), bgcolor=HEAD_BG,
                                   border_radius=ft.BorderRadius(6, 6, 0, 0))
        table = ft.Container(ft.Column([self.header, self.list], spacing=0, expand=True),
                             bgcolor=TABLE_BG, border=ft.Border.all(1, LINE), border_radius=6, expand=True)
        self.control = ft.Column([
            ft.Container(buttons, bgcolor=CARD, border_radius=10, padding=12),
            table,
        ], spacing=10, expand=True)
        self._draw_header()
        self.log.dirty = True
        self.refresh()

    @property
    def log(self) -> WwvLog:
        return self.logs[self.mode]

    @property
    def cols(self):
        return WCY_COLS if self.mode == "wcy" else WWV_COLS

    @staticmethod
    def _cell(content, width):
        return ft.Container(content, width=width, expand=width is None)

    def _draw_header(self) -> None:
        self.header.content = ft.Row([self._cell(ft.Text(h, weight=ft.FontWeight.BOLD, color=INK), w)
                                      for h, w in self.cols], spacing=0)

    def _on_mode(self, e) -> None:
        self.mode = self.which.value or "wwv"
        self.clear_btn.content = ft.Text(f"Clear {self.mode.upper()}")
        self._draw_header()
        self.log.dirty = True
        self.refresh()
        e.page.update()

    def _values(self, r) -> list[str]:
        when = [f"{r.day:%d-%b-%Y}", f"{r.hour:02d}Z", str(r.sfi), str(r.a), str(r.k)]
        src = f"<{r.source}>" if r.source else ""
        if isinstance(r, WcyReport):
            return when + [str(r.expk), str(r.r), wcy_word(r.sa), wcy_word(r.gmf), "yes" if r.aurora else "", src]
        return when + [r.forecast, src]

    def _row(self, r) -> ft.Control:
        kc = k_color(r.k)
        cells = []
        for (h, w), v in zip(self.cols, self._values(r)):
            color = kc if h in ("K", "A") and kc else INK
            weight = ft.FontWeight.BOLD if color != INK else None
            cells.append(self._cell(ft.Text(v, color=color, weight=weight, no_wrap=True,
                                            overflow=ft.TextOverflow.ELLIPSIS), w))
        return ft.Container(ft.Row(cells, spacing=0), height=30, padding=ft.Padding(16, 0, 16, 0),
                            border=ft.Border(bottom=ft.BorderSide(1, LINE)))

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
