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
    on_new_confirmations = None  # set by the app: opens New confirmations (award, band)
    def __init__(self, logbook: Logbook | None, *, title: str, subtitle: str, band: str = "6m",
                 universe: frozenset[str] | None = None, search: bool = False):
        self.logbook = logbook
        self.title, self.subtitle, self.band = title, subtitle, band
        self.universe = universe  # None = list the confirmed grids only (VUCC)
        self.needed_only = False
        self.paper_only = False  # just the grids confirmed by a paper card (✓*)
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
        self._paper = lb.paper_grids(self.band) if lb else set()  # ✓*: a paper card, not (yet) LoTW
        grids = sorted(self.universe) if self.universe is not None else sorted(confirmed)
        have = confirmed & set(grids)
        total = len(grids)

        needed_box = ft.Checkbox(label="Show Needed Only", value=self.needed_only, on_change=self._on_needed)
        paper_box = ft.Checkbox(label="Show Paper Only", value=self.paper_only, on_change=self._on_paper,
                                disabled=not (self._paper & have) and not self.paper_only,
                                tooltip="Only the grids confirmed by a paper card (marked *), not by LoTW")
        info = []
        if lb is not None:
            info.append(f"Last updated: {lb.last_sync or 'not since this version, run a LoTW sync'}")
        if lb is None:
            info.append("No LoTW logbook yet: use Settings > Sync LoTW.")
        elif confirmed and not details:
            info.append("Do a full LoTW sync once (Settings > Sync LoTW) to fill in callsigns and dates.")

        n_paper = len(self._paper & have)
        paper_span = ([ft.TextSpan(f"     {n_paper} by paper card{'s' if n_paper != 1 else ''} (marked *)",
                                   style=ft.TextStyle(size=14, color=ft.Colors.ON_SURFACE_VARIANT))]
                      if n_paper else [])
        count = (ft.Text(spans=[
            ft.TextSpan(f"Confirmed: {len(have)}/{total}", style=ft.TextStyle(size=18, weight=ft.FontWeight.BOLD)),
            ft.TextSpan(f"     ({100 * len(have) / total:.1f}% complete)", style=ft.TextStyle(size=16, color=GREEN)),
        ] + paper_span) if self.universe is not None else
            ft.Text(spans=[ft.TextSpan(f"Confirmed: {len(have)} grids",
                                       style=ft.TextStyle(size=18, weight=ft.FontWeight.BOLD))] + paper_span))
        compare_btn = ft.TextButton(content=ft.Text("Compare with LoTW..."), icon=ft.Icons.COMPARE_ARROWS,
                                    on_click=self._ask_compare, disabled=lb is None,
                                    tooltip="Paste LoTW's grid list and see which grids differ")
        account = lb.account.name if lb and lb.account else None
        self.card.controls = [
            ft.Row([ft.Text(self.title, size=22, weight=ft.FontWeight.BOLD)] +
                   ([ft.Container(ft.Text(account, size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.BLACK),
                                  bgcolor=ft.Colors.AMBER_200, border_radius=12,
                                  padding=ft.Padding(10, 3, 10, 3), tooltip="Award account")] if account else []),
                   spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text(self.subtitle, size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Container(height=4),
            # checkboxes in a wrapping Row take a whole line unless they have a width
            ft.Row([count, ft.Container(width=40)]
                   + ([ft.Container(needed_box, width=190)] if self.universe is not None else [])
                   + [ft.Container(paper_box, width=180), compare_btn] + self._new_confirmations_button(),
                   vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True),
            ft.Text("   ".join(info), size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        ]

        rows = [g for g in grids if not (self.needed_only and g in have)]
        if self.paper_only:
            rows = [g for g in rows if g in have and g in self._paper]
        if self.query:
            rows = [g for g in rows if g.startswith(self.query)]
        self.list.controls = [self._row(g, g in have, details.get(g)) for g in rows]
        self.count_text.value = (f"Showing {len(rows)} grid{'s' if len(rows) != 1 else ''} confirmed by paper card"
                                 if self.paper_only else
                                 f"Showing {len(rows)} grids" + (f" ({total - len(have)} needed)"
                                                                 if self.universe is not None else ""))

    def _new_confirmations_button(self) -> list[ft.Control]:
        if not self.on_new_confirmations:
            return []
        award = "ffma" if self.universe is not None else "vucc"
        return [ft.TextButton(content=ft.Text("New confirmations"), icon=ft.Icons.FIBER_NEW_OUTLINED,
                              tooltip="The grids your LoTW syncs newly confirmed: the call and the date",
                              on_click=lambda e: self.on_new_confirmations(award, self.band))]

    def _row(self, grid: str, have: bool, detail) -> ft.Control:
        if have:
            badge = ft.Container(ft.Text(grid, size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.BLACK),
                                 bgcolor=GREEN, border_radius=4, padding=ft.Padding(6, 3, 6, 3))
            if grid in self._paper:  # confirmed by a paper card (your ADIF), not LoTW
                badge = ft.Row([badge, ft.Text("*", size=16, weight=ft.FontWeight.BOLD, color=GREEN)],
                               spacing=3, tight=True, tooltip="Confirmed by a paper card (from your ADIF import)")
        else:
            badge = ft.Text(grid, size=12, weight=ft.FontWeight.BOLD, color=RED)
        call, when = detail if detail else ("", "")
        return ft.Container(
            ft.Row([ft.Container(ft.Row([badge], tight=True), width=GRID_W),  # Row: badge hugs the text
                    ft.Text(call, width=CALL_W, size=13, weight=ft.FontWeight.BOLD),
                    ft.Text(short_date(when), size=12, color=ft.Colors.ON_SURFACE_VARIANT)],
                   spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            height=32, padding=ft.Padding(16, 0, 16, 0), border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))

    # ------------------------------------------------------------ compare with LoTW

    def _ask_compare(self, e) -> None:
        page = e.control.page
        box = ft.TextField(multiline=True, min_lines=8, max_lines=14, width=620, autofocus=True,
                           hint_text="Paste LoTW's grid list here")
        result = ft.ListView([], spacing=4, height=240)

        def go(_):
            out = self.logbook.compare_grids(self.band, box.value or "")
            details = self.logbook.grid_details(self.band)

            def line(g, why):
                call, when = details.get(g, ("", ""))
                extra = " · ".join(x for x in (call, short_date(when), why) if x)
                return ft.Text(f"{g}   {extra}", size=13, selectable=True)

            if not out["same"] and not out["only_lotw"]:
                result.controls = [ft.Text("No grids found in what you pasted.", color=ft.Colors.ERROR)]
            else:
                result.controls = [ft.Text(f"{out['same']} grids are on both.", weight=ft.FontWeight.BOLD)]
                if len(out["only_app"]) > 50:  # most likely only part of LoTW's page was pasted
                    result.controls.append(ft.Text("Lots of grids are missing from what you pasted: "
                                                   "make sure you copied LoTW's whole list.",
                                                   size=12, color=ft.Colors.ERROR))
                result.controls.append(ft.Text(f"Only in LRspots ({len(out['only_app'])}):",
                                               weight=ft.FontWeight.BOLD, color=ft.Colors.TERTIARY))
                result.controls += [line(g, "paper card" if g in self._paper else "LoTW QSL")
                                    for g in out["only_app"]] or [ft.Text("none", size=13)]
                result.controls.append(ft.Text(f"Only in LoTW's list ({len(out['only_lotw'])}):",
                                               weight=ft.FontWeight.BOLD, color=ft.Colors.TERTIARY))
                result.controls += [line(g, "") for g in out["only_lotw"]] or [ft.Text("none", size=13)]
            page.update()

        page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Compare {self.band} grids with LoTW"),
            content=ft.Column([
                ft.Text("On LoTW, open Awards, then this award's account, and the page that lists your grids. "
                        "Select it all (Ctrl+A), copy (Ctrl+C) and paste it below. "
                        "Everything that isn't a grid is ignored.", size=13),
                box, result,
            ], tight=True, spacing=10, width=640),
            actions=[ft.TextButton(content=ft.Text("Close"), on_click=lambda _: page.pop_dialog()),
                     ft.Button(content=ft.Text("Compare"), icon=ft.Icons.COMPARE_ARROWS, on_click=go)]))

    def _on_search(self, e) -> None:
        self.query = (e.control.value or "").strip().upper()
        self.reload()

    def _clear_search(self, e) -> None:
        self.query = ""
        self.search_box.value = ""
        self.reload()

    def _on_needed(self, e) -> None:
        self.needed_only = bool(e.control.value)
        if self.needed_only:
            self.paper_only = False  # a needed grid has no paper card: one or the other
        self.reload()

    def _on_paper(self, e) -> None:
        self.paper_only = bool(e.control.value)
        if self.paper_only:
            self.needed_only = False
        self.reload()


def ffma_view(logbook: Logbook | None) -> GridAwardView:
    return GridAwardView(logbook, title="ARRL FFMA Progress (6 Meters)",
                         subtitle="Fred Fish Memorial Award - 488 Grid Squares", universe=ffma_grids())


def vucc_view(logbook: Logbook | None) -> GridAwardView:
    return GridAwardView(logbook, title="VUCC Progress (6 Meters)",
                         subtitle="VHF/UHF Century Club - all confirmed grid squares", search=True)
