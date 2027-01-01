"""Block tab: blocked DX calls, spotters, cluster nodes and comment words.

A blocked spot never shows, never highlights and never alerts or speaks,
whatever the Watch list or the Alerts say. Entries can also be added from
a spot's block button on Live Spots.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

from app.blocklist import BEACON_CALLS, KINDS, LABELS, BlockList

CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
HINT = ft.Colors.ON_SURFACE_VARIANT

HINTS = {
    "calls": "D2UY, *PIRATE  (D2UY also blocks D2UY/P)",
    "spotters": "W3LPL (and his skimmer), VU2OY-# (skimmer only)",
    "nodes": "XX9JUNK-1",
    "words": "word, a phrase, idiot*",
}
HELP = {
    "calls": "Spots OF these stations.",
    "spotters": "Spots MADE BY these spotters or skimmers.",
    "nodes": "Spots that came through these cluster nodes (N4ZKF-1), not spotters.",
    "words": "Spots with these words in the comment (any case).",
}


class BlockTab:
    def __init__(self, blocklist: BlockList, on_changed: Callable[[BlockList], None],
                 blocked_count: Callable[[], int]):
        self.bl, self.on_changed, self.blocked_count = blocklist, on_changed, blocked_count
        self.fields = {k: ft.TextField(hint_text=HINTS[k], dense=True, expand=True,
                                       capitalization=(ft.TextCapitalization.NONE if k == "words"
                                                       else ft.TextCapitalization.CHARACTERS),
                                       on_submit=lambda e, k=k: self._add(k)) for k in KINDS}
        self.lists = {k: ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True) for k in KINDS}
        self.counts = {k: ft.Text("", size=12, color=HINT) for k in KINDS}
        self.err = ft.Text("", color=ft.Colors.ERROR, size=12)
        self.session = ft.Text("", size=12, color=HINT)
        self.beacon_switch = ft.Switch(label="Hide the NCDXF beacons", value=self.bl.beacons,
                                       on_change=self._on_beacons,
                                       tooltip="The NCDXF/IARU beacon network (the list is in ncdxf_beacons.json)")

        def card(k):
            return ft.Container(ft.Column([
                ft.Row([ft.Text(LABELS[k], size=16, weight=ft.FontWeight.BOLD), self.counts[k]],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text(HELP[k], size=12, color=HINT),
                ft.Row([self.fields[k], ft.IconButton(icon=ft.Icons.ADD, tooltip="Block",
                                                      on_click=lambda e, k=k: self._add(k))], spacing=4),
                ft.Container(self.lists[k], border=ft.Border.all(1, DIVIDER), border_radius=6, expand=True),
            ], spacing=8, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                bgcolor=CARD, border_radius=10, padding=14, expand=True)

        self.control = ft.Column([
            ft.Row([ft.Column([ft.Text("Block", size=18, weight=ft.FontWeight.BOLD),
                               ft.Text("(local)", size=12, color=ft.Colors.TERTIARY)], spacing=0,
                              tooltip="Blocking works in this app only; the cluster still sends the spots."),
                    ft.Text("Blocked spots never show, highlight, alert or speak, even for Watch-list calls "
                            "and Alarms. Wildcards * and ? work. To block straight from a spot, turn on "
                            "the Block column in Settings > Spot table.", size=12, color=HINT, expand=True),
                    self.session], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.beacon_switch, ft.Text(
                f"The {len(BEACON_CALLS)} beacons (4U1UN, W6WX, KH6RS, CS3B...) on their five frequencies, "
                "14100, 18110, 21150, 24930 and 28200 kHz. The same calls anywhere else still show.",
                size=12, color=HINT, expand=True)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.err,
            ft.Row([card(k) for k in KINDS], spacing=12, expand=True,
                   vertical_alignment=ft.CrossAxisAlignment.STRETCH),
        ], spacing=8, expand=True)
        self.rebuild()

    def rebuild(self) -> None:
        for k in KINDS:
            items = self.bl.items(k)
            self.counts[k].value = f"{len(items)} blocked" if items else ""
            self.lists[k].controls = [
                ft.Container(ft.Row([
                    ft.Text(x, font_family="Consolas", weight=ft.FontWeight.BOLD, expand=True,
                            no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS, tooltip=x),
                    ft.IconButton(icon=ft.Icons.CLOSE, icon_size=16, icon_color=ft.Colors.RED_400,
                                  tooltip=f"Unblock {x}", on_click=lambda e, k=k, x=x: self._remove(k, x)),
                ], spacing=0), padding=ft.Padding(10, 0, 4, 0), border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))
                for x in items] or [ft.Container(ft.Text("Nothing blocked", color=ft.Colors.OUTLINE), padding=10)]
        self.refresh_count()

    def refresh_count(self) -> bool:
        n = self.blocked_count()
        text = f"{n} spot{'s' if n != 1 else ''} blocked this session" if n else ""
        if text != self.session.value:
            self.session.value = text
            return True
        return False

    def add(self, kind: str, value: str) -> bool:
        """Also used by the block button on Live Spots."""
        if not self.bl.add(kind, value):
            return False
        self.rebuild()
        self.on_changed(self.bl)
        return True

    def _add(self, kind: str) -> None:
        f = self.fields[kind]
        added = False
        text = f.value or ""
        parts = text.split(",") if kind == "words" else text.replace(",", " ").split()  # words may be phrases
        for part in parts:
            added |= self.add(kind, part)
        if text.strip() and not added:
            self.err.value = ("Already blocked" if kind == "words"
                              else "Already blocked, or not a callsign (letters, digits, / - and * ?)")
        else:
            self.err.value = ""
            f.value = ""

    def _on_beacons(self, e) -> None:
        self.bl.beacons = bool(self.beacon_switch.value)
        self.on_changed(self.bl)
        self.rebuild()
        e.page.update()

    def _remove(self, kind: str, value: str) -> None:
        self.bl.remove(kind, value)
        self.rebuild()
        self.on_changed(self.bl)
