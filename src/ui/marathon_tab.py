"""Marathon tab: the CQ DX Marathon (countries and CQ zones worked this
calendar year, once each) and, with its switch on, the Marathon Challenge
(the same countries and zones counted again on each of 80-10 m).

Worked is enough: a plain check (white in dark mode), blank when not worked
yet. What's active here also highlights spots: Marathon in teal, the
Challenge in light green (the switches turn the built-in highlights on).
"""

from __future__ import annotations

import datetime as _dt
from typing import Callable

import flet as ft

from engine.logbook import MARATHON_CHALLENGE_BANDS, MARATHON_ZONES

from .challenge import GREEN, ChallengeView

YEAR = "YEAR"
ZONE_BOX = 17
HINT = ft.Colors.ON_SURFACE_VARIANT
TIP = ("CQ DX Marathon: one point for each DXCC entity and each CQ zone worked this\n"
       "calendar year (UTC), once each, any mode, 160 through 6 m (2 m and up don't\n"
       "count). Worked is enough, no QSL.\n"
       "The Challenge: the same countries and zones counted again on each of 80, 40, 30,\n"
       "20, 17, 15, 12 and 10 m, added up.\n"
       "Counted from your LoTW QSOs and your ADIF imports. For QSOs that aren't\n"
       "confirmed yet, tick \"Also download all QSOs\" in Sync LoTW (or import your\n"
       "logger's ADIF); the zone comes from CTY.DAT.\n"
       "DXCC entities only: the CQ list's extras (GM/Shetland, IT9, TA1, 4U1VIC,\n"
       "JW/Bear Island) aren't counted yet.")


class MarathonView(ChallengeView):
    COLS = (YEAR, *MARATHON_CHALLENGE_BANDS)
    LABELS = {YEAR: "This year", **{b: b.upper() for b in MARATHON_CHALLENGE_BANDS}}
    AWARD = "marathon"
    year: int | None = None  # None: this year (UTC)

    def __init__(self, logbook, cty, challenge: bool = False,
                 on_challenge: Callable[[bool], None] | None = None):
        self.challenge = challenge
        self.on_challenge = on_challenge or (lambda on: None)
        self.challenge_switch = ft.Switch(label="Marathon Challenge (80-10 m by band)", value=challenge,
                                          on_change=self._toggle_challenge,
                                          tooltip="Count each country and zone again on each of 80 to 10 m, "
                                                  "and highlight spots new on their band")
        super().__init__(logbook, cty)
        self.goto_field.hint_text = "Go to: XT"
        self._show_challenge_cols()

    # ------------------------------------------------------------ the Challenge switch

    def _show_challenge_cols(self) -> None:
        for b in MARATHON_CHALLENGE_BANDS:
            self.band_boxes[b].visible = self.challenge
            self.band_boxes[b].value = self.challenge
        self.bands = [YEAR, *MARATHON_CHALLENGE_BANDS] if self.challenge else [YEAR]
        self._build_summary()
        self._build_table()

    def _toggle_challenge(self, e) -> None:
        self.challenge = bool(self.challenge_switch.value)
        self.on_challenge(self.challenge)
        self._show_challenge_cols()
        e.page.update()

    # ------------------------------------------------------------ data

    def _year(self) -> int:
        return self.year or _dt.datetime.now(_dt.timezone.utc).year

    def _matrix(self) -> dict[int, set[str]]:
        y = self._year()
        m: dict[int, set[str]] = {}
        for code in self.logbook.marathon_dxcc.get(y, ()):
            m.setdefault(code, set()).add(YEAR)
        for code, band in self.logbook.marathon_band_dxcc.get(y, ()):
            m.setdefault(code, set()).add(band)
        return m

    def _worked_matrix(self) -> dict[int, set[str]]:
        return {}

    def _paper_matrix(self) -> dict[int, set[str]]:
        return {}

    def _special_mark(self, col: str, have: set) -> ft.Control | None:
        """Worked, not confirmed: a plain check, or nothing."""
        if col in have:
            return ft.Icon(ft.Icons.CHECK, color=ft.Colors.ON_SURFACE, size=16)
        return ft.Container(width=16, height=16)

    # ------------------------------------------------------------ summary

    def _build_summary(self) -> None:
        if not getattr(self, "challenge_switch", None):
            return  # still being built
        if not self.logbook:
            self.summary.controls = [ft.Row([ft.Text("CQ DX Marathon", size=16, weight=ft.FontWeight.BOLD),
                                             ft.Text("No LoTW logbook yet: use Settings > Sync LoTW.")],
                                            spacing=20)]
            return
        this_year = _dt.datetime.now(_dt.timezone.utc).year
        year = self._year()
        m = self.logbook.marathon(year)
        years = sorted(set(m["years"]) | {this_year})
        dim = ft.TextStyle(size=12, color=HINT)
        bold = ft.TextStyle(size=14, weight=ft.FontWeight.BOLD)

        def go(step: int):
            def click(e):
                i = years.index(year) + step if year in years else len(years) - 1
                self.year = years[max(0, min(len(years) - 1, i))]
                self.reload()
                if e.page is not None:
                    e.page.update()
            return click

        head = ft.Row([
            ft.Text("CQ DX Marathon", size=16, weight=ft.FontWeight.BOLD),
            ft.IconButton(icon=ft.Icons.CHEVRON_LEFT, icon_size=18, tooltip="Earlier year",
                          on_click=go(-1), disabled=not years or year <= years[0]),
            ft.Text(str(year), size=14, weight=ft.FontWeight.BOLD),
            ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT, icon_size=18, tooltip="Later year",
                          on_click=go(1), disabled=year >= years[-1]),
            ft.Icon(ft.Icons.INFO_OUTLINE, size=16, color=HINT, tooltip=TIP),
            ft.Container(width=16),
            ft.Text(spans=[ft.TextSpan("Countries ", style=dim), ft.TextSpan(f"{m['countries']}", style=bold),
                           ft.TextSpan("   Zones ", style=dim),
                           ft.TextSpan(f"{len(m['zones'])}/{MARATHON_ZONES}", style=bold),
                           ft.TextSpan("   Score ", style=dim),
                           ft.TextSpan(f"{m['score']}", style=ft.TextStyle(size=15, weight=ft.FontWeight.BOLD,
                                                                           color=GREEN))]),
            ft.Container(width=16),
            self.challenge_switch,
        ], spacing=0, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        rows: list[ft.Control] = [head, self._zone_row("Zones", set(m["zones"]), year)]
        if self.challenge:
            ch = self.logbook.marathon_challenge(year)
            zn = self.logbook.marathon_band_zones.get(year, set())
            rows.append(ft.Row([
                ft.Text(spans=[ft.TextSpan("Challenge ", style=ft.TextStyle(size=14, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"{ch['score']}", style=ft.TextStyle(size=15, weight=ft.FontWeight.BOLD,
                                                                             color=GREEN))]),
                *[ft.Container(ft.Text(spans=[
                    ft.TextSpan(f"{b.upper()} ", style=ft.TextStyle(size=11, weight=ft.FontWeight.BOLD)),
                    ft.TextSpan(f"{v['countries']}+{v['zones']}", style=ft.TextStyle(size=11, color=HINT))]),
                    width=84, tooltip=f"{b}: {v['countries']} countries and {v['zones']} zones this year")
                  for b, v in ch["bands"].items()],
            ], spacing=6, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER))
            for b in MARATHON_CHALLENGE_BANDS:
                rows.append(self._zone_row(b.upper(), {z for z, bb in zn if bb == b}, year, small=True))
        self.summary.controls = rows

    def _zone_row(self, label: str, worked: set[int], year: int, small: bool = False) -> ft.Control:
        size = 14 if small else ZONE_BOX
        boxes = []
        for z in range(1, MARATHON_ZONES + 1):
            on = z in worked
            boxes.append(ft.Container(
                ft.Text(str(z), size=8 if small else 9, color=ft.Colors.BLACK if on else HINT,
                        weight=ft.FontWeight.BOLD if on else None),
                width=size, height=size, alignment=ft.Alignment.CENTER, border_radius=3,
                bgcolor=GREEN if on else None,
                border=None if on else ft.Border.all(1, ft.Colors.with_opacity(0.3, ft.Colors.ON_SURFACE)),
                tooltip=f"CQ zone {z}{' on ' + label.lower() if small else ''}: "
                        f"{'worked' if on else 'not worked yet'} in {year}"))
        return ft.Row([ft.Container(ft.Text(label, size=11, color=HINT), width=44), *boxes], spacing=2)
