"""Grid award tabs: header card + grid list.

FFMA lists all 488 grids: confirmed ones as a green badge with the call
and date of the earliest confirming QSO, needed ones in red.
VUCC lists every confirmed 6m grid, with a search box.
Counts and lists are for the current award account (e.g. N4LR-EM50).
"""

from __future__ import annotations

from datetime import date

import flet as ft

from engine import Logbook, ffma_grids

GREEN = ft.Colors.GREEN_400
RED = ft.Colors.ERROR
CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
GRID_W, CALL_W = 200, 220


def short_date(iso: str) -> str:
    """"2024-06-30" -> "06/30/24", as the old app showed it."""
    try:
        return date.fromisoformat(iso).strftime("%m/%d/%y")
    except (TypeError, ValueError):
        return ""


class GridAwardView:
    def __init__(self, logbook: Logbook | None, *, title: str, subtitle: str, band: str = "6m",
                 universe: frozenset[str] | None = None, search: bool = False):
        self.logbook = logbook
        self.title, self.subtitle, self.band = title, subtitle, band
        self.universe = universe  # None = list the confirmed grids only (VUCC)
        self.needed_only = False
        self.query = ""
        self.search_box = ft.TextField(hint_text="Search Grid", width=300, dense=True, on_change=self._on_search,
                                       suffix=ft.IconButton(icon=ft.Icons.CLOSE, icon_size=16, tooltip="Clear",
                                                            on_click=self._clear_search)) if search else None

        self.card = ft.Column(spacing=8)
        self.list = ft.ListView(expand=True, spacing=0, item_extent=32)
        self.count_text = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        header = ft.Container(
            ft.Row([ft.Text("Grid", weight=ft.FontWeight.BOLD, width=GRID_W),
                    ft.Text("Callsign", weight=ft.FontWeight.BOLD, width=CALL_W),
                    ft.Text("Date", weight=ft.FontWeight.BOLD)], spacing=0),
            padding=ft.Padding(16, 10, 16, 10), bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.ON_SURFACE))
        table = ft.Container(ft.Column([header, self.list], spacing=0, expand=True),
                             border=ft.Border.all(1, DIVIDER), border_radius=6, expand=True)
        top = [ft.Container(self.card, bgcolor=CARD, border_radius=10, padding=20)]
        if self.search_box is not None:
            top.append(self.search_box)
        self.control = ft.Column(top + [self.count_text, table], spacing=10, expand=True)
        self.reload()

    def reload(self) -> None:
        lb = self.logbook
        confirmed = set(lb.confirmed_grids.get(self.band, set())) if lb else set()
        details = lb.grid_details(self.band) if lb else {}
        grids = sorted(self.universe) if self.universe is not None else sorted(confirmed)
        have = confirmed & set(grids)
        total = len(grids)

        needed_box = ft.Checkbox(label="Show Needed Only", value=self.needed_only, on_change=self._on_needed)
        info = []
        if lb is not None:
            info.append(f"Last updated: {lb.last_sync or 'not since this version, run a LoTW sync'}")
        if lb is None:
            info.append("No LoTW logbook yet: use Settings > Sync LoTW.")
        elif confirmed and not details:
            info.append("Do a full LoTW sync once (Settings > Sync LoTW) to fill in callsigns and dates.")

        count = (ft.Text(spans=[
            ft.TextSpan(f"Confirmed: {len(have)}/{total}", style=ft.TextStyle(size=18, weight=ft.FontWeight.BOLD)),
            ft.TextSpan(f"     ({100 * len(have) / total:.1f}% complete)", style=ft.TextStyle(size=16, color=GREEN)),
        ]) if self.universe is not None else
            ft.Text(f"Confirmed: {len(have)} grids", size=18, weight=ft.FontWeight.BOLD))
        account = lb.account.name if lb and lb.account else None
        self.card.controls = [
            ft.Row([ft.Text(self.title, size=22, weight=ft.FontWeight.BOLD)] +
                   ([ft.Container(ft.Text(account, size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.BLACK),
                                  bgcolor=ft.Colors.AMBER_200, border_radius=12,
                                  padding=ft.Padding(10, 3, 10, 3), tooltip="Award account")] if account else []),
                   spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text(self.subtitle, size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Container(height=4),
            ft.Row([count, ft.Container(width=40)] + ([needed_box] if self.universe is not None else []),
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text("   ".join(info), size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        ]

        rows = [g for g in grids if not (self.needed_only and g in have)]
        if self.query:
            rows = [g for g in rows if g.startswith(self.query)]
        self.list.controls = [self._row(g, g in have, details.get(g)) for g in rows]
        self.count_text.value = f"Showing {len(rows)} grids" + (f" ({total - len(have)} needed)"
                                                                 if self.universe is not None else "")

    def _row(self, grid: str, have: bool, detail) -> ft.Control:
        if have:
            badge = ft.Container(ft.Text(grid, size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.BLACK),
                                 bgcolor=GREEN, border_radius=4, padding=ft.Padding(6, 3, 6, 3))
        else:
            badge = ft.Text(grid, size=12, weight=ft.FontWeight.BOLD, color=RED)
        call, when = detail if detail else ("", "")
        return ft.Container(
            ft.Row([ft.Container(ft.Row([badge], tight=True), width=GRID_W),  # Row: badge hugs the text
                    ft.Text(call, width=CALL_W, size=13, weight=ft.FontWeight.BOLD),
                    ft.Text(short_date(when), size=12, color=ft.Colors.ON_SURFACE_VARIANT)],
                   spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            height=32, padding=ft.Padding(16, 0, 16, 0), border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))

    def _on_search(self, e) -> None:
        self.query = (e.control.value or "").strip().upper()
        self.reload()

    def _clear_search(self, e) -> None:
        self.query = ""
        self.search_box.value = ""
        self.reload()

    def _on_needed(self, e) -> None:
        self.needed_only = bool(e.control.value)
        self.reload()


def ffma_view(logbook: Logbook | None) -> GridAwardView:
    return GridAwardView(logbook, title="ARRL FFMA Progress (6 Meters)",
                         subtitle="Fred Fish Memorial Award - 488 Grid Squares", universe=ffma_grids())


def vucc_view(logbook: Logbook | None) -> GridAwardView:
    return GridAwardView(logbook, title="VUCC Progress (6 Meters)",
                         subtitle="VHF/UHF Century Club - all confirmed grid squares", search=True)
