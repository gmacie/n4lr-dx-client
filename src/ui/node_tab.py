"""Settings > Cluster node: settings stored on the CC Cluster node (server).

Bands first: the node's band/mode filter (DXBM), like VE7CC's Bands tab.
Ask reads it from the node and ticks the boxes; Tell sends the boxes to the
node. Ticked = the node sends spots in that slot.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

from app import dxbm

HINT = ft.Colors.ON_SURFACE_VARIANT
CARD = ft.Colors.with_opacity(0.05, ft.Colors.ON_SURFACE)
COL_W = 90
LABEL_W = 70


class NodeSettings:
    def __init__(self, send_command: Callable[[str], None], connected: Callable[[], bool]):
        self.send_command = send_command
        self.connected = connected
        self.boxes: dict[str, ft.Checkbox] = {}
        self.unknown: set[str] = set()  # rejected slots the grid doesn't show: kept as they are
        self.refused_slots: set[str] = set()  # slots the node answered "Invalid Filter" to
        self.note = ft.Text("Press Ask to read your node's band settings.", size=12, color=HINT)

        def box(slot: str) -> ft.Checkbox:
            cb = ft.Checkbox(value=True, tooltip=slot, on_change=self._changed)
            self.boxes[slot] = cb
            return cb

        centre = ft.Alignment.CENTER
        head = ft.Row([ft.Container(width=LABEL_W)] +
                      [ft.Container(ft.Text(dxbm.MODE_LABELS[m], weight=ft.FontWeight.BOLD), width=COL_W,
                                    alignment=centre) for m in dxbm.MODES], spacing=0)
        rows = [head]
        for label, prefix, ms in dxbm.ROWS:
            cells = [ft.Container(ft.Text(label, weight=ft.FontWeight.BOLD), width=LABEL_W)]
            if ms[0] in dxbm.WHOLE_BAND:  # one slot for the whole band (MW)
                cells += [ft.Container(box(f"{prefix}-{ms[0]}"), width=COL_W, height=34, alignment=centre),
                          ft.Container(ft.Text("whole band", size=12, color=HINT), width=COL_W, alignment=centre)]
            else:
                cells += [ft.Container(box(f"{prefix}-{m}") if m in ms else None, width=COL_W, height=34,
                                       alignment=centre) for m in dxbm.MODES]
            rows.append(ft.Row(cells, spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        def all_or_none(value: bool):
            def go(e):
                for cb in self.boxes.values():
                    cb.value = value
                self._changed(e)
            return go

        buttons = ft.Row([
            ft.Button(content=ft.Text("Ask"), icon=ft.Icons.DOWNLOAD, on_click=self._ask,
                      tooltip="Read the band settings from the node (sends SH/FILTER DXBM)"),
            ft.Button(content=ft.Text("Tell"), icon=ft.Icons.UPLOAD, on_click=self._tell,
                      tooltip="Send these band settings to the node\n"
                              "(SET/FILTER DXBM/OFF, then SET/FILTER DXBM/REJECT for the unticked slots)"),
            ft.Container(width=12),
            ft.TextButton(content=ft.Text("All"), on_click=all_or_none(True)),
            ft.TextButton(content=ft.Text("None"), on_click=all_or_none(False)),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        self.control = ft.Column([
            ft.Row([ft.Text("Bands", size=16, weight=ft.FontWeight.BOLD),
                    ft.Text("(server)", size=12, color=ft.Colors.ERROR)], spacing=8,
                   vertical_alignment=ft.CrossAxisAlignment.END),
            ft.Text("Ticked = your cluster node sends spots in that slot. Unticked slots aren't sent to you at "
                    "all, which also cuts the traffic. Slots are frequency ranges (Digital = the RTTY / data "
                    "part of the band), not the mode the spotter typed. The band tick boxes on Live Spots are "
                    "separate: they only hide spots in this app.", size=12, color=HINT, width=640),
            buttons,
            self.note,
            ft.Row([ft.Container(ft.Column(rows, spacing=0), bgcolor=CARD, border_radius=10, padding=14)]),
        ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)

    # ------------------------------------------------------------ node replies
    def refused(self, slot: str) -> None:
        """The node said "Invalid Filter = <slot>": it doesn't know that slot."""
        self.refused_slots.add(slot)
        self.unknown.discard(slot)

    def set_rejected(self, rejected: set[str]) -> None:
        """The node said which slots it rejects: tick the rest."""
        for slot, cb in self.boxes.items():
            cb.value = slot not in rejected
        self.unknown = {t for t in rejected if t not in self.boxes}
        n = len(rejected)
        order = {t: i for i, t in enumerate(dxbm.SLOTS)}
        listed = sorted(rejected, key=lambda t: (order.get(t, len(order)), t))  # in grid order
        self.note.value = ("Your node sends every band slot." if n == 0
                           else f"Your node leaves out {n} slot{'s' if n != 1 else ''}: {', '.join(listed)}.")
        if self.refused_slots:
            self.note.value += f" It didn't accept: {', '.join(sorted(self.refused_slots))}."
        self.note.color = ft.Colors.SECONDARY

    # ------------------------------------------------------------ buttons
    def _changed(self, e) -> None:
        self.note.value = "Changed here: press Tell to send it to the node."
        self.note.color = ft.Colors.TERTIARY
        if e is not None and e.page is not None:
            e.page.update()

    def _not_connected(self, e) -> bool:
        if self.connected():
            return False
        self.note.value = "Not connected to a cluster node."
        self.note.color = ft.Colors.ERROR
        e.page.update()
        return True

    def _ask(self, e) -> None:
        if self._not_connected(e):
            return
        self.note.value = "Asking the node..."
        self.note.color = HINT
        self.send_command("SH/FILTER DXBM")
        e.page.update()

    def _tell(self, e) -> None:
        if self._not_connected(e):
            return
        rejected = ({s for s, cb in self.boxes.items() if not cb.value} | self.unknown) - self.refused_slots
        self.refused_slots = set()
        for cmd in dxbm.tell_commands(rejected):
            self.send_command(cmd)
        self.note.value = "Sent to the node; waiting for its answer..."
        self.note.color = HINT
        e.page.update()
