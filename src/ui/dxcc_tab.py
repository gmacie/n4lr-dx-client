"""DXCC tab: entity x mode grid (Mixed, Digital, SSB, CW), like Challenge.

Uses the LoTW data the app already has: the DXCC award record (with paper
cards) and LoTW confirmations. A later version may add "worked" (W) marks.
"""

from __future__ import annotations

import flet as ft

from .challenge import CARD, GREEN, ChallengeView, legend, pct

MODES = ("MIXED", "DIGI", "PHONE", "CW")
LABELS = {"MIXED": "Mixed", "DIGI": "Digital", "PHONE": "SSB", "CW": "CW"}


class DxccView(ChallengeView):
    COLS = MODES
    AWARD = "dxcc"
    LABELS = LABELS

    def _matrix(self) -> dict[int, set[str]]:
        return {code: set(cols) for code, cols in self.logbook.mode_matrix().items()}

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
        self.summary.controls = dxcc_rows  # the Marathon has its own tab (0.9.34)


    def _import_text(self) -> str:
        imp = self.logbook.adif_import if self.logbook else None
        if not imp:
            return "Paper cards and W: import your logger's ADIF in Settings > Data"
        return f"Last ADIF import {imp.get('file') or ''}, {imp.get('when') or '?'}"


__all__ = ["DxccView", "CARD"]
