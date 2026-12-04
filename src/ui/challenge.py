"""Challenge tab: DXCC Challenge progress card, band picker, entity x band grid.

Same layout as the old app. 60m is shown (column and its own count) but,
as in the ARRL Challenge, is not part of the Challenge slot total.
"""

from __future__ import annotations

import flet as ft

from engine import CHALLENGE_BANDS, CtyDat, Logbook

BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m")
GREEN = ft.Colors.GREEN_400
CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
NAME_W, PREFIX_W, BAND_W = 230, 90, 88


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.1f}%" if d else "0%"


class ChallengeView:
    def __init__(self, logbook: Logbook | None, cty: CtyDat | None):
        self.logbook = logbook
        self.cty = cty
        self.bands: list[str] = list(BANDS)
        self.needed_only = False
        self.sort_key = "prefix"
        self.sort_reverse = False

        self.summary = ft.Column(spacing=8)
        self.count_text = ft.Text("", size=12, color=ft.Colors.GREY_400)
        self.header = ft.Row(spacing=0)
        self.list = ft.ListView(expand=True, spacing=0, item_extent=30)

        self.band_boxes = {b: ft.Checkbox(label=b.upper(), value=True, on_change=self._on_band) for b in BANDS}
        self.needed_switch = ft.Switch(label="Show Needed Only", value=False, on_change=self._on_needed)
        controls = ft.Container(ft.Column([
            ft.Row([ft.TextButton(content=ft.Text("All Bands"), on_click=lambda e: self._all(True)),
                    ft.TextButton(content=ft.Text("No Bands"), on_click=lambda e: self._all(False)),
                    ft.Container(width=20), self.needed_switch]),
            ft.Row(list(self.band_boxes.values()), spacing=4, scroll=ft.ScrollMode.AUTO),
        ], spacing=6), bgcolor=CARD, border_radius=10, padding=12)

        table = ft.Container(ft.Column([
            ft.Container(self.header, padding=ft.Padding(12, 8, 12, 8),
                         bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.ON_SURFACE)),
            self.list,
        ], spacing=0, expand=True), border=ft.Border.all(1, DIVIDER), border_radius=6, expand=True)

        self.control = ft.Column([
            ft.Container(self.summary, bgcolor=CARD, border_radius=10, padding=20),
            controls, self.count_text, table,
        ], spacing=10, expand=True)
        self.reload()

    # ------------------------------------------------------------ data

    def reload(self) -> None:
        """Recompute everything from the logbook (after a LoTW sync)."""
        self._entities = []
        if self.logbook:
            matrix = self.logbook.band_matrix()
            for e in self.logbook.dxcc_list.current():
                prefix = (self.cty.prefix_for(e.code) if self.cty else None) or e.prefix
                self._entities.append((e.name, prefix, matrix.get(e.code, set())))
        self._build_summary()
        self._build_table()

    def _build_summary(self) -> None:
        if not self.logbook:
            self.summary.controls = [ft.Text("DXCC Challenge Progress", size=22, weight=ft.FontWeight.BOLD),
                                     ft.Text("No LoTW logbook yet: use Settings > Sync LoTW.")]
            return
        st = self.logbook.stats()
        total = st["dxcc_total"]
        ch, s60 = st["challenge_slots"], st["slots_60m"]
        ch_max, all_max = total * len(CHALLENGE_BANDS), total * (len(CHALLENGE_BANDS) + 1)
        counts = dict(st["challenge_by_band"], **{"60m": s60})

        def band_line(b):
            n = counts.get(b, 0)
            return ft.Row([
                ft.Text(f"{b.upper()}: {n}/{total} ({100 * n / total:.0f}%)", size=13, width=170),
                ft.ProgressBar(value=n / total if total else 0, width=120, bar_height=6,
                               color=GREEN if b != "60m" else ft.Colors.GREY_500,
                               bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.ON_SURFACE)),
            ], spacing=8)

        half = (len(BANDS) + 1) // 2
        self.summary.controls = [
            ft.Text("DXCC Challenge Progress", size=22, weight=ft.FontWeight.BOLD),
            ft.Text(spans=[ft.TextSpan(f"Total Entities: {st['dxcc_confirmed']}/{total} ",
                                       style=ft.TextStyle(size=17, weight=ft.FontWeight.BOLD)),
                           ft.TextSpan(f"({pct(st['dxcc_confirmed'], total)})",
                                       style=ft.TextStyle(size=17, color=GREEN))]),
            ft.Text(spans=[ft.TextSpan(f"Challenge Slots: {ch}/{ch_max} ", style=ft.TextStyle(size=15)),
                           ft.TextSpan("(excludes 60m)   ", style=ft.TextStyle(size=12, color=ft.Colors.GREY_400)),
                           ft.TextSpan(f"60m Slots: {s60}/{total}", style=ft.TextStyle(size=15))]),
            ft.Text(spans=[ft.TextSpan(f"Total Slots: {ch + s60}/{all_max} ", style=ft.TextStyle(size=15)),
                           ft.TextSpan(f"({pct(ch + s60, all_max)} complete)",
                                       style=ft.TextStyle(size=15, color=GREEN))]),
            ft.Container(height=6),
            ft.Text("Band Progress:", weight=ft.FontWeight.BOLD),
            ft.Row([ft.Column([band_line(b) for b in BANDS[:half]], spacing=4),
                    ft.Column([band_line(b) for b in BANDS[half:]], spacing=4)],
                   spacing=40, vertical_alignment=ft.CrossAxisAlignment.START),
        ]

    # ------------------------------------------------------------ table


    def _build_table(self) -> None:
        bands = [b for b in BANDS if b in self.bands]

        def head(text, width, key=None):
            t = ft.Text(text, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_200 if key else None)
            if key == self.sort_key:  # icons, not ▲/▼ characters: always drawn, whatever the font
                arrow = ft.Icons.ARROW_DOWNWARD if self.sort_reverse else ft.Icons.ARROW_UPWARD
                t = ft.Row([t, ft.Icon(arrow, size=14, color=ft.Colors.BLUE_200)], spacing=4, tight=True)
            return ft.Container(t, width=width, on_click=(lambda e, k=key: self._sort(k)) if key else None,
                                tooltip="Click to sort" if key else None,
                                alignment=ft.Alignment.CENTER if not key else ft.Alignment.CENTER_LEFT)

        self.header.controls = [head("Country", NAME_W, "name"), head("Prefix", PREFIX_W, "prefix")] + \
                               [head(b.upper(), BAND_W) for b in bands]

        rows = self._entities
        if self.needed_only:
            rows = [r for r in rows if any(b not in r[2] for b in bands)]
        idx = 0 if self.sort_key == "name" else 1
        rows = sorted(rows, key=lambda r: (r[idx].upper(), r[0]), reverse=self.sort_reverse)

        def row(name, prefix, have):
            cells = [ft.Container(ft.Text(name, size=13, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
                                          tooltip=name), width=NAME_W),
                     ft.Container(ft.Text(prefix, size=13, weight=ft.FontWeight.BOLD), width=PREFIX_W)]
            cells += [ft.Container(ft.Icon(ft.Icons.CHECK, color=GREEN, size=16) if b in have else None,
                                   width=BAND_W, alignment=ft.Alignment.CENTER) for b in bands]
            return ft.Container(ft.Row(cells, spacing=0), height=30, padding=ft.Padding(12, 0, 12, 0),
                                border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))

        self.list.controls = [row(*r) for r in rows]
        self.count_text.value = f"Showing {len(rows)} entities"

    # ------------------------------------------------------------ events

    def _sort(self, key: str) -> None:
        if self.sort_key == key:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_key, self.sort_reverse = key, False
        self._build_table()

    def _on_band(self, e) -> None:
        self.bands = [b for b, cb in self.band_boxes.items() if cb.value]
        self._build_table()

    def _all(self, on: bool) -> None:
        for cb in self.band_boxes.values():
            cb.value = on
        self._on_band(None)

    async def _on_needed(self, e) -> None:
        self.needed_only = bool(e.control.value)
        self._build_table()
        self.list.update()
        self.count_text.update()
        await self.list.scroll_to(offset=0, duration=0)  # back to the top of the new list
