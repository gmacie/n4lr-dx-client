"""DXCC tab: entity x mode grid (Mixed, Digital, SSB, CW), like Challenge.

Uses the LoTW data the app already has: the DXCC award record (with paper
cards) and LoTW confirmations. A later version may add "worked" (W) marks.
"""

from __future__ import annotations

import datetime as _dt

import flet as ft

from engine.logbook import MARATHON_ZONES

from .challenge import CARD, GREEN, ChallengeView, legend, pct

ZONE_BOX = 17
MARATHON_TIP = ("CQ DX Marathon: one point for each DXCC entity and each CQ zone worked this\n"
                "calendar year (UTC), once each, any mode, 160 through 6 m (2 m and up don't\n"
                "count). Worked is enough, no QSL.\n"
                "Counted from your LoTW QSOs and your ADIF imports. For QSOs that aren't\n"
                "confirmed yet, tick \"Also download all QSOs\" in Sync LoTW (or import your\n"
                "logger's ADIF), and the zone comes from CTY.DAT.\n"
                "DXCC entities only: the CQ list's five extras (GM/Shetland, IT9, TA1, 4U1VIC,\n"
                "JW/Bear Island) aren't counted, nor the 8-band Marathon Challenge.")

MODES = ("MIXED", "DIGI", "PHONE", "CW")
LABELS = {"MIXED": "Mixed", "DIGI": "Digital", "PHONE": "SSB", "CW": "CW"}


MARATHON = "MARATHON"  # the column: worked this Marathon year (✓) or not (✗)


class DxccView(ChallengeView):
    COLS = MODES + (MARATHON,)
    AWARD = "dxcc"
    LABELS = {**LABELS, MARATHON: "Marathon"}
    marathon_year: int | None = None  # None: this year (UTC)

    def _special_mark(self, col: str, have: set) -> ft.Control | None:
        """Marathon counts worked, not confirmed: a plain check (white in dark
        mode, black in light), nothing when not worked yet."""
        if col != MARATHON:
            return None
        if col in have:
            return ft.Icon(ft.Icons.CHECK, color=ft.Colors.ON_SURFACE, size=16)
        return ft.Container(width=16, height=16)

    def _year(self) -> int:
        return self.marathon_year or _dt.datetime.now(_dt.timezone.utc).year

    def _marathon_block(self) -> ft.Control:
        this_year = _dt.datetime.now(_dt.timezone.utc).year
        year = self._year()
        m = self.logbook.marathon(year)
        years = sorted(set(m["years"]) | {this_year})
        dim = ft.TextStyle(size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        bold = ft.TextStyle(size=14, weight=ft.FontWeight.BOLD)

        def go(step: int):
            def click(e):
                i = years.index(year) + step if year in years else len(years) - 1
                self.marathon_year = years[max(0, min(len(years) - 1, i))]
                self.reload()  # the Marathon column follows the year
                if e.page is not None:
                    e.page.update()
            return click

        worked = set(m["zones"])
        boxes = []
        for z in range(1, MARATHON_ZONES + 1):
            on = z in worked
            boxes.append(ft.Container(
                ft.Text(str(z), size=9, color=ft.Colors.BLACK if on else ft.Colors.ON_SURFACE_VARIANT,
                        weight=ft.FontWeight.BOLD if on else None),
                width=ZONE_BOX, height=ZONE_BOX, alignment=ft.Alignment.CENTER, border_radius=3,
                bgcolor=GREEN if on else None,
                border=None if on else ft.Border.all(1, ft.Colors.with_opacity(0.3, ft.Colors.ON_SURFACE)),
                tooltip=f"CQ zone {z}: {'worked' if on else 'not worked yet'} in {year}"))
        zone_rows = [ft.Row(boxes[i:i + 20], spacing=2) for i in range(0, MARATHON_ZONES, 20)]

        return ft.Container(ft.Column([
            ft.Row([
                ft.Text("CQ DX Marathon", size=16, weight=ft.FontWeight.BOLD),
                ft.IconButton(icon=ft.Icons.CHEVRON_LEFT, icon_size=18, tooltip="Earlier year",
                              on_click=go(-1), disabled=not years or year <= years[0]),
                ft.Text(str(year), size=14, weight=ft.FontWeight.BOLD),
                ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT, icon_size=18, tooltip="Later year",
                              on_click=go(1), disabled=year >= years[-1]),
                ft.Icon(ft.Icons.INFO_OUTLINE, size=16, color=ft.Colors.ON_SURFACE_VARIANT, tooltip=MARATHON_TIP),
            ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text(spans=[ft.TextSpan("Countries ", style=dim), ft.TextSpan(f"{m['countries']}", style=bold),
                           ft.TextSpan("   Zones ", style=dim),
                           ft.TextSpan(f"{len(worked)}/{MARATHON_ZONES}", style=bold),
                           ft.TextSpan("   Score ", style=dim),
                           ft.TextSpan(f"{m['score']}", style=ft.TextStyle(size=15, weight=ft.FontWeight.BOLD,
                                                                           color=GREEN))]),
            *zone_rows,
        ], spacing=4, tight=True), padding=ft.Padding(16, 0, 0, 0),
            border=ft.Border(left=ft.BorderSide(1, ft.Colors.with_opacity(0.2, ft.Colors.ON_SURFACE))))

    def _matrix(self) -> dict[int, set[str]]:
        m = {code: set(cols) for code, cols in self.logbook.mode_matrix().items()}
        for code in self.logbook.marathon_dxcc.get(self._year(), ()):  # worked this Marathon year
            m.setdefault(code, set()).add(MARATHON)
        return m

    def _worked_matrix(self) -> dict[int, set[str]]:
        return self.logbook.worked_mode_matrix()

    def _paper_matrix(self) -> dict[int, set[str]]:
        return self.logbook.paper_mode_matrix()

    def _build_summary(self) -> None:
        if not self.logbook:
            self.summary.controls = [ft.Row([ft.Text("DXCC", size=16, weight=ft.FontWeight.BOLD),
                                             ft.Text("No LoTW logbook yet: use Settings > Sync LoTW.")],
                                            spacing=20)]
            return
        total = len(self._entities)
        counts = {m: sum(1 for r in self._entities if m in r[2]) for m in MODES}
        dim = ft.TextStyle(size=12, color=ft.Colors.ON_SURFACE_VARIANT)

        def cell(m):
            n = counts[m]
            return ft.Container(ft.Column([
                ft.Text(spans=[ft.TextSpan(f"{LABELS[m]} ", style=ft.TextStyle(size=12, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"{n}/{total} · {pct(n, total)}", style=dim)]),
                ft.ProgressBar(value=n / total if total else 0, width=150, bar_height=5, color=GREEN,
                               bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.ON_SURFACE)),
            ], spacing=3, tight=True), width=170,
                tooltip=f"{LABELS[m]}: {n} of {total} current entities confirmed")

        mixed = counts["MIXED"]
        worked_only = sum(1 for r in self._entities if "MIXED" in r[3] and "MIXED" not in r[2])
        dxcc_rows = [
            ft.Row([
                ft.Text(spans=[ft.TextSpan("DXCC  ", style=ft.TextStyle(size=16, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"{mixed}/{total} ", style=ft.TextStyle(size=14, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"({pct(mixed, total)})", style=ft.TextStyle(size=13, color=GREEN)),
                               *([ft.TextSpan(f"  +{worked_only} worked",
                                              style=ft.TextStyle(size=13, color=ft.Colors.TERTIARY))]
                                 if worked_only else []),
                               ft.TextSpan("  Mixed, current entities", style=dim)]),
                legend(self.logbook.paper_count("dxcc")),
                *self._new_confirmations_button(),
                ft.Text(self._import_text(), size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ], wrap=True, spacing=24),
            ft.Row([cell(m) for m in MODES], spacing=10, scroll=ft.ScrollMode.AUTO),
        ]
        self.summary.controls = [ft.Row([ft.Column(dxcc_rows, spacing=6, expand=True), self._marathon_block()],
                                        vertical_alignment=ft.CrossAxisAlignment.START, spacing=16)]


    def _import_text(self) -> str:
        imp = self.logbook.adif_import if self.logbook else None
        if not imp:
            return "Paper cards and W: import your logger's ADIF in Settings > Data"
        return f"Last ADIF import {imp.get('file') or ''}, {imp.get('when') or '?'}"


__all__ = ["DxccView", "CARD"]
