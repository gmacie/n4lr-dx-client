"""Settings > Cluster node: settings stored on the CC Cluster node (server).

Bands first: the node's band/mode filter (DXBM), like VE7CC's Bands tab.
Ask reads it from the node and ticks the boxes; Tell sends the boxes to the
node. Ticked = the node sends spots in that slot.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

from app import bandtime, dxbm
from app.dialects import CC, Dialect, dialect_for
from app.node_types import other

from .node_note import note_card

HINT = ft.Colors.ON_SURFACE_VARIANT
CARD = ft.Colors.with_opacity(0.05, ft.Colors.ON_SURFACE)
COL_W = 90
LABEL_W = 70


class NodeSettings:
    def __init__(self, send_command: Callable[[str], None], connected: Callable[[], bool],
                 startup: dict | None = None, save: Callable[[], None] | None = None):
        self.send_command = send_command
        self.connected = connected
        self.startup = startup if startup is not None else {}  # Settings.cluster_startup, edited here
        self.dialect: Dialect = CC  # the connected node's: its commands for Ask / Tell
        self.save = save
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

        bands_block = ft.Column([
            ft.Row([ft.Text("Bands", size=16, weight=ft.FontWeight.BOLD),
                    ft.Text("(server)", size=12, color=ft.Colors.ERROR)], spacing=8,
                   vertical_alignment=ft.CrossAxisAlignment.END),
            ft.Text("Ticked = your cluster node sends spots in that slot. Unticked slots aren't sent to you at "
                    "all, which also cuts the traffic. Slots are frequency ranges (Digital = the RTTY / data "
                    "part of the band), not the mode the spotter typed. The band tick boxes on Live Spots are "
                    "separate: they only hide spots in this app.", size=12, color=HINT, width=440),
            buttons,
            ft.Container(self.note, width=440),
            ft.Container(ft.Column(rows, spacing=0), bgcolor=CARD, border_radius=10, padding=14),
        ], spacing=10)
        self.cc_view = ft.Row([bands_block, ft.Container(width=30), self._time_block()],
                              vertical_alignment=ft.CrossAxisAlignment.START)
        self.other_view = ft.Container(visible=False)  # DXSpider, AR-Cluster: a note instead
        self.control = ft.Column([self.other_view, self.cc_view], spacing=10, scroll=ft.ScrollMode.AUTO,
                                 expand=True)

    def set_software(self, software: str, put: Callable[[str], None] | None = None) -> None:
        """The server's software: CC Cluster (or not known) shows the settings;
        DXSpider or AR-Cluster shows a note with their commands instead."""
        t = other(software)
        self.dialect = dialect_for(software)
        self.cc_view.visible = t is None
        self.other_view.visible = t is not None
        self.other_view.content = ft.Column([self._startup_block(t), note_card(
            t, "The Cluster node settings here", put)], spacing=14, tight=True) if t else None

    def _startup_block(self, t) -> ft.Control:
        """The commands LRspots sends each time it logs in to this kind of node."""
        box = ft.TextField(label=f"Commands sent after logging in to {t.name}", multiline=True,
                           min_lines=2, max_lines=8, width=520, text_style=ft.TextStyle(font_family="Consolas"),
                           value="\n".join(self.startup.get(t.key, [])),
                           helper="One per line, sent at every login. {call} = your call and SSID.")
        saved = ft.Text("", size=12, color=HINT)

        def lines() -> list[str]:
            return [x.strip() for x in (box.value or "").splitlines() if x.strip()]

        def keep(e=None) -> None:
            if lines() != self.startup.get(t.key, []):
                self.startup[t.key] = lines()
                if self.save:
                    self.save()
                saved.value = "Saved: used from the next connection."
                saved.update()

        def send_now(e) -> None:
            keep()
            if not self.connected():
                saved.value = "Not connected: they'll be sent when you connect."
            else:
                from app.node_types import with_call  # noqa: PLC0415
                from . import node_note  # noqa: PLC0415

                for cmd in lines():
                    self.send_command(with_call(cmd, node_note.callsign()))
                saved.value = f"Sent {len(lines())} command(s); the replies are on Cluster Log."
            saved.update()

        box.on_blur = keep
        return ft.Container(ft.Column([
            ft.Text("Your startup commands", size=16, weight=ft.FontWeight.BOLD),
            box,
            ft.Row([ft.Button(content=ft.Text("Save"), icon=ft.Icons.SAVE, on_click=keep),
                    ft.Button(content=ft.Text("Send now"), icon=ft.Icons.SEND, on_click=send_now,
                              tooltip="Save, and send them to the node now"),
                    saved], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=8, tight=True), bgcolor=CARD, border_radius=10, padding=16, width=900)

    # ------------------------------------------------------------ time filter
    def _time_block(self) -> ft.Control:
        """Each band's spots only between two UTC times (VE7CC's Time Filter)."""
        self.times: dict[str, tuple[ft.TextField, ft.TextField]] = {}
        self.time_note = ft.Text("Press Ask to read your node's time filter.", size=12, color=HINT)

        def field(band: str) -> ft.TextField:
            return ft.TextField(width=90, dense=True, max_length=None, hint_text="HHMM",
                                text_align=ft.TextAlign.CENTER, on_change=self._time_changed,
                                tooltip=f"{band}m: UTC, HHMM. Blank Start and Stop = no time filter")

        rows = [ft.Row([ft.Container(width=LABEL_W),
                        ft.Container(ft.Text("Start", weight=ft.FontWeight.BOLD), width=100,
                                     alignment=ft.Alignment.CENTER),
                        ft.Container(ft.Text("Stop", weight=ft.FontWeight.BOLD), width=100,
                                     alignment=ft.Alignment.CENTER)], spacing=0)]
        for band in bandtime.BANDS:
            a, b = field(band), field(band)
            self.times[band] = (a, b)
            rows.append(ft.Row([ft.Container(ft.Text(f"{band}m", weight=ft.FontWeight.BOLD), width=LABEL_W),
                                ft.Container(a, width=100, alignment=ft.Alignment.CENTER),
                                ft.Container(b, width=100, alignment=ft.Alignment.CENTER)],
                               spacing=0, height=40, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        def clear_all(e):
            for a, b in self.times.values():
                a.value = b.value = ""
            self._time_changed(e)

        buttons = ft.Row([
            ft.Button(content=ft.Text("Ask"), icon=ft.Icons.DOWNLOAD, on_click=self._ask_times,
                      tooltip="Read the time filter from the node (sends SH/FILTER BANDTIME)"),
            ft.Button(content=ft.Text("Tell"), icon=ft.Icons.UPLOAD, on_click=self._tell_times,
                      tooltip="Send these times to the node (SET/FILTER BANDTIME/OFF, then\n"
                              "SET/FILTER/<band> BANDTIME/PASS start,stop for each band with times)"),
            ft.Container(width=12),
            ft.TextButton(content=ft.Text("Clear all"), on_click=clear_all),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        return ft.Column([
            ft.Row([ft.Text("Time filter", size=16, weight=ft.FontWeight.BOLD),
                    ft.Text("(server)", size=12, color=ft.Colors.ERROR)], spacing=8,
                   vertical_alignment=ft.CrossAxisAlignment.END),
            ft.Text("Spots on a band are only sent between its Start and Stop times (UTC). "
                    "2200 to 1230 runs overnight. Leave both blank and that band's spots come all day.",
                    size=12, color=HINT, width=380),
            buttons,
            ft.Container(self.time_note, width=380),
            ft.Container(ft.Column(rows, spacing=0), bgcolor=CARD, border_radius=10, padding=14),
        ], spacing=10)

    def clear_times(self) -> None:
        """Before an answer from the node: bands it doesn't list have no filter."""
        for a, b in self.times.values():
            a.value = b.value = ""

    def set_time(self, band: str, start: str, stop: str) -> None:
        """One line of the node's answer ("Filter/160 set to Pass 2200 - 1230")."""
        if band in self.times:
            a, b = self.times[band]
            a.value, b.value = start, stop
        n = sum(1 for a, _b in self.times.values() if a.value)
        self.time_note.value = f"Your node has a time filter on {n} band{'s' if n != 1 else ''}."
        self.time_note.color = ft.Colors.SECONDARY

    def _time_changed(self, e) -> None:
        self.time_note.value = "Changed here: press Tell to send it to the node."
        self.time_note.color = ft.Colors.TERTIARY
        if e is not None and e.page is not None:
            e.page.update()

    def ask_times(self) -> None:
        self.clear_times()
        self.time_note.value = "Your node has no time filter (no band listed)."
        self.time_note.color = HINT
        cmd = self.dialect.ask_times()
        if cmd:
            self.send_command(cmd)

    def _ask_times(self, e) -> None:
        if self._not_connected(e):
            return
        self.ask_times()
        e.page.update()

    def _tell_times(self, e) -> None:
        if self._not_connected(e):
            return
        times, problem = bandtime.check({b: (a.value, s.value) for b, (a, s) in self.times.items()})
        if problem:
            self.time_note.value, self.time_note.color = problem, ft.Colors.ERROR
            e.page.update()
            return
        cmds = self.dialect.tell_times(times)
        self.clear_times()  # the SH/FILTER at the end fills them back from the node's answer
        self.time_note.value = "Sent to the node; waiting for its answer..."
        self.time_note.color = HINT
        for cmd in cmds:
            self.send_command(cmd)
        e.page.update()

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
        cmd = self.dialect.ask_bands()
        if cmd:
            self.send_command(cmd)
        e.page.update()

    def _tell(self, e) -> None:
        if self._not_connected(e):
            return
        rejected = ({s for s, cb in self.boxes.items() if not cb.value} | self.unknown) - self.refused_slots
        self.refused_slots = set()
        for cmd in self.dialect.tell_bands(rejected):
            self.send_command(cmd)
        self.note.value = "Sent to the node; waiting for its answer..."
        self.note.color = HINT
        e.page.update()
