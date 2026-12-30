"""Challenge tab: DXCC Challenge progress card, band picker, entity x band grid.

Same layout as the old app. 60m is shown (column and its own count) but,
as in the ARRL Challenge, is not part of the Challenge slot total.
"""

from __future__ import annotations

import flet as ft

from app.entity_search import find_goto

from engine import CHALLENGE_BANDS, CtyDat, Logbook

BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m")
GREEN = ft.Colors.GREEN_400
CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
NAME_W, PREFIX_W, BAND_W = 230, 90, 88


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.1f}%" if d else "0%"



def legend(paper: int = 0) -> ft.Row:
    """What the marks mean (Challenge and DXCC headers): ✓* and W come from
    your ADIF import. Icons, like the grid (the font has no ✓ or ✗)."""
    def label(t):
        return ft.Text(t, size=12, color=ft.Colors.ON_SURFACE_VARIANT)

    check = lambda: ft.Icon(ft.Icons.CHECK, color=GREEN, size=15)
    star = ft.Text("*", color=GREEN, weight=ft.FontWeight.BOLD, size=14)
    w = ft.Text("W", color=ft.Colors.TERTIARY, weight=ft.FontWeight.BOLD, size=13)
    x = ft.Icon(ft.Icons.CLOSE, color=ft.Colors.RED_400, size=15)
    pair = lambda *c: ft.Row(list(c), spacing=3, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
    return ft.Row([pair(check(), label("LoTW")),
                   pair(ft.Row([check(), star], spacing=0, tight=True),
                        label(f"paper card (your ADIF): {paper}" if paper else "paper card (your ADIF)")),
                   pair(w, label("worked, not confirmed")),
                   pair(x, label("needed"))],
                  spacing=14, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)


class ChallengeView:
    # the columns (bands here; modes on the DXCC tab) and how they're labelled
    COLS: tuple[str, ...] = BANDS
    NAME_HEAD, PREFIX_HEAD = "Country", "Prefix"  # the States tab: State, Code
    LABELS: dict[str, str] = {b: b.upper() for b in BANDS}

    def _matrix(self) -> dict[int, set[str]]:
        """{entity code: the columns it's confirmed in}."""
        return self.logbook.band_matrix()

    def _worked_matrix(self) -> dict[int, set[str]]:
        """{entity code: the columns it's worked in} (the W marks)."""
        return self.logbook.worked_band_matrix()

    def _paper_matrix(self) -> dict[int, set[str]]:
        """{entity code: the columns confirmed only by a paper card} (✓*)."""
        return self.logbook.paper_band_matrix()

    on_new_confirmations = None  # set by the app: opens New confirmations (award, band)
    AWARD = "challenge"  # which New confirmations this tab's button shows

    def _new_confirmations_button(self) -> list[ft.Control]:
        if not self.on_new_confirmations:
            return []
        return [ft.TextButton(content=ft.Text("New confirmations"), icon=ft.Icons.FIBER_NEW_OUTLINED,
                              tooltip="What your LoTW syncs newly confirmed for this award: the call,\n"
                                      "the date and what it filled",
                              on_click=lambda e: self.on_new_confirmations(self.AWARD))]

    def __init__(self, logbook: Logbook | None, cty: CtyDat | None):
        self.logbook = logbook
        self.cty = cty
        self.bands: list[str] = list(self.COLS)
        self.needed_only = False
        self.goto = ""  # Go to: the list starts at the first prefix / country matching this
        self.sort_key = "prefix"
        self.sort_reverse = False

        self.summary = ft.Column(spacing=6)
        self.header = ft.Row(spacing=0)
        self.list = ft.ListView(expand=True, spacing=0, item_extent=30)

        self.band_boxes = {b: ft.Checkbox(label=self.LABELS[b], value=True, on_change=self._on_band)
                           for b in self.COLS}
        self.needed_switch = ft.Switch(label="Needed only", value=False, on_change=self._on_needed, scale=0.85)
        self.goto_field = ft.TextField(hint_text="Go to: XT", width=150, dense=True, on_change=self._on_goto,
                                       capitalization=ft.TextCapitalization.CHARACTERS,
                                       tooltip="Type a prefix (XT) or a country (Burkina): the list jumps there.\n"
                                               "Clear it to see the whole list again.")
        self.goto_note = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        # one compact line: band buttons, needed switch, band ticks, count
        controls = ft.Container(ft.Row(
            [ft.TextButton(content=ft.Text("All"), on_click=lambda e: self._all(True)),
             ft.TextButton(content=ft.Text("None"), on_click=lambda e: self._all(False)),
             self.needed_switch, self.goto_field,
             ft.IconButton(icon=ft.Icons.CLOSE, icon_size=16, tooltip="Clear: back to the whole list",
                           on_click=self._clear_goto),
             self.goto_note, ft.Container(width=8)]
            + list(self.band_boxes.values()),
            spacing=0, scroll=ft.ScrollMode.AUTO, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=CARD, border_radius=8, padding=ft.Padding(6, 0, 12, 0), height=44)

        self.table_col = ft.Column([
            ft.Container(self.header, padding=ft.Padding(12, 6, 12, 6),
                         bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.ON_SURFACE)),
            self.list,
        ], spacing=0, expand=True)
        table = ft.Container(self.table_col, border=ft.Border.all(1, DIVIDER), border_radius=6, expand=True)

        # kept short so laptop screens still show plenty of countries
        self.control = ft.Column([
            ft.Container(self.summary, bgcolor=CARD, border_radius=8, padding=ft.Padding(14, 8, 14, 10)),
            controls, table,
        ], spacing=6, expand=True)
        self.reload()

    # ------------------------------------------------------------ data

    def reload(self) -> None:
        """Recompute everything from the logbook (after a LoTW sync)."""
        self._entities = []
        if self.logbook:
            matrix, worked, paper = self._matrix(), self._worked_matrix(), self._paper_matrix()
            for e in self.logbook.dxcc_list.current():
                prefix = (self.cty.prefix_for(e.code) if self.cty else None) or e.prefix
                self._entities.append((e.name, prefix, matrix.get(e.code, set()), worked.get(e.code, set()),
                                       paper.get(e.code, set())))
        self._build_summary()
        self._build_table()

    def _build_summary(self) -> None:
        if not self.logbook:
            self.summary.controls = [ft.Row([ft.Text("DXCC Challenge", size=16, weight=ft.FontWeight.BOLD),
                                             ft.Text("No LoTW logbook yet: use Settings > Sync LoTW.")],
                                            spacing=20)]
            return
        st = self.logbook.stats()
        total = st["dxcc_total"]
        ch, s60 = st["challenge_slots"], st["slots_60m"]
        ch_max, all_max = total * len(CHALLENGE_BANDS), total * (len(CHALLENGE_BANDS) + 1)
        counts = dict(st["challenge_by_band"], **{"60m": s60})

        def band_cell(b):
            n = counts.get(b, 0)
            return ft.Container(ft.Column([
                ft.Text(spans=[ft.TextSpan(f"{b.upper()} ", style=ft.TextStyle(size=11, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"{n} · {100 * n / total:.0f}%" if total else "0",
                                           style=ft.TextStyle(size=11, color=ft.Colors.ON_SURFACE_VARIANT))]),
                ft.ProgressBar(value=n / total if total else 0, width=96, bar_height=5,
                               color=GREEN if b != "60m" else ft.Colors.OUTLINE,
                               bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.ON_SURFACE)),
            ], spacing=3, tight=True), width=106,
                tooltip=f"{b}: {n} of {total} entities confirmed" + (" (not part of the Challenge)" if b == "60m" else ""))

        dim = ft.TextStyle(size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.summary.controls = [
            ft.Row([
                # "DXCC Challenge 2634/3400": the heading is the label, no second "Challenge"
                ft.Text(spans=[ft.TextSpan("DXCC Challenge  ", style=ft.TextStyle(size=16, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"{ch}/{ch_max} ", style=ft.TextStyle(size=14, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan("(excl. 60m)", style=dim)]),
                ft.Text(spans=[ft.TextSpan("60m ", style=dim),
                               ft.TextSpan(f"{s60}/{total}", style=ft.TextStyle(size=14))]),
                ft.Text(spans=[ft.TextSpan("Total ", style=dim),
                               ft.TextSpan(f"{ch + s60}/{all_max} ", style=ft.TextStyle(size=14)),
                               ft.TextSpan(f"({pct(ch + s60, all_max)})", style=ft.TextStyle(size=13, color=GREEN))]),
                # entities last, set apart: a different award from the Challenge slots
                ft.Container(width=1, height=18, bgcolor=ft.Colors.with_opacity(0.3, ft.Colors.ON_SURFACE),
                             margin=ft.Margin(24, 0, 2, 0)),
                ft.Text(spans=[ft.TextSpan("Entities ", style=dim),
                               ft.TextSpan(f"{st['dxcc_confirmed']}/{total} ",
                                           style=ft.TextStyle(size=14, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"({pct(st['dxcc_confirmed'], total)})",
                                           style=ft.TextStyle(size=13, color=GREEN))]),
                legend(self.logbook.paper_count("slots")),
                *self._new_confirmations_button(),
            ], spacing=22, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([band_cell(b) for b in BANDS], spacing=4, scroll=ft.ScrollMode.AUTO),
        ]

    # ------------------------------------------------------------ table


    def _special_mark(self, col: str, have: set) -> ft.Control | None:
        """A column drawn its own way (the DXCC tab's Marathon), else None."""
        return None

    def _build_table(self) -> None:
        bands = [b for b in self.COLS if b in self.bands]

        def head(text, width, key=None):
            t = ft.Text(text, weight=ft.FontWeight.BOLD, color=ft.Colors.PRIMARY if key else None)
            if key == self.sort_key:  # icons, not ▲/▼ characters: always drawn, whatever the font
                arrow = ft.Icons.ARROW_DOWNWARD if self.sort_reverse else ft.Icons.ARROW_UPWARD
                t = ft.Row([t, ft.Icon(arrow, size=14, color=ft.Colors.PRIMARY)], spacing=4, tight=True)
            return ft.Container(t, width=width, on_click=(lambda e, k=key: self._sort(k)) if key else None,
                                tooltip="Click to sort" if key else None,
                                alignment=ft.Alignment.CENTER if not key else ft.Alignment.CENTER_LEFT)

        band_w = BAND_W
        if len(bands) == 1:
            # one band: its heading gives the count instead of the band name
            # ("Confirmed 168", or with Needed only "Unconfirmed 172")
            b = bands[0]
            have = sum(1 for r in self._entities if b in r[2])
            label = f"Unconfirmed {len(self._entities) - have}" if self.needed_only else f"Confirmed {have}"
            band_w = 150
            band_heads = [head(label, band_w)]
            band_heads[0].tooltip = f"{self.LABELS[b]}: {have} of {len(self._entities)} entities confirmed"
        else:
            band_heads = [head(self.LABELS[b], band_w) for b in bands]
        self.header.controls = [head(self.NAME_HEAD, NAME_W, "name"),
                                head(self.PREFIX_HEAD, PREFIX_W, "prefix")] + band_heads

        rows = self._entities
        if self.needed_only:
            rows = [r for r in rows if any(b not in r[2] for b in bands)]
        idx = 0 if self.sort_key == "name" else 1
        rows = sorted(rows, key=lambda r: (r[idx].upper(), r[0]), reverse=self.sort_reverse)

        def mark(b, have, worked, paper):
            special = self._special_mark(b, have)
            if special is not None:
                return special
            if b in paper:  # confirmed by a paper card (your logger's ADIF), not LoTW
                return ft.Row([ft.Icon(ft.Icons.CHECK, color=GREEN, size=16),
                               ft.Text("*", color=GREEN, weight=ft.FontWeight.BOLD, size=15)],
                              spacing=0, tight=True, tooltip="Confirmed by a paper card (from your ADIF import)")
            if b in have:
                return ft.Icon(ft.Icons.CHECK, color=GREEN, size=16)
            if b in worked:  # worked, not confirmed (your ADIF import, or LoTW's all-QSOs)
                return ft.Text("W", color=ft.Colors.TERTIARY, weight=ft.FontWeight.BOLD, size=14,
                               tooltip="Worked, not confirmed")
            return ft.Icon(ft.Icons.CLOSE, color=ft.Colors.RED_400, size=16)  # still needed

        def row(name, prefix, have, worked=frozenset(), paper=frozenset()):
            cells = [ft.Container(ft.Text(name, size=13, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
                                          tooltip=name), width=NAME_W),
                     ft.Container(ft.Text(prefix, size=13, weight=ft.FontWeight.BOLD), width=PREFIX_W)]
            cells += [ft.Container(mark(b, have, worked, paper), width=band_w, alignment=ft.Alignment.CENTER)
                      for b in bands]
            return ft.Container(ft.Row(cells, spacing=0), height=30, padding=ft.Padding(12, 0, 12, 0),
                                border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))

        hit = None
        if self.goto:
            hit = find_goto(rows, self.goto)
            if hit is None:
                self.goto_note.value, self.goto_note.color = "not found", ft.Colors.ERROR
            else:
                self.goto_note.value, self.goto_note.color = "", ft.Colors.ON_SURFACE_VARIANT
                rows = rows[hit:]  # the list starts at the match (see _fresh_list)
        else:
            self.goto_note.value = ""
        self.list.controls = [row(*r) for r in rows]
        if hit is not None and self.list.controls:  # mark the one you went to
            self.list.controls[0].bgcolor = ft.Colors.with_opacity(0.14, ft.Colors.PRIMARY)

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

    def _on_needed(self, e) -> None:
        self.needed_only = bool(e.control.value)
        self._fresh_list()
        self._build_table()

    def _fresh_list(self) -> None:
        # Back to the top: swap in a fresh list (it starts at the top). Asking the
        # old list to scroll_to() needs a reply from the screen, and in the desktop
        # app that reply sometimes never came (10 s timeout error). So Go to
        # starts the list at the match instead of scrolling to it.
        self.list = ft.ListView(expand=True, spacing=0, item_extent=30)
        self.table_col.controls[1] = self.list

    def _on_goto(self, e) -> None:
        self.goto = (self.goto_field.value or "").strip()
        self._fresh_list()
        self._build_table()
        e.page.update()

    def _clear_goto(self, e) -> None:
        self.goto_field.value = ""
        self._on_goto(e)
