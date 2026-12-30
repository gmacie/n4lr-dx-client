"""States tab: WAS (the 50 US states) from LoTW and your ADIF, like the DXCC
tab, and above it the node's state filter (like CC User's State tab).

The table: Mixed, CW, Phone, Digital, then the bands. Marks as on the
other award tabs: ✓ LoTW, ✓* paper card, W worked, ✗ needed. DC counts as
Maryland.

The state filter tells a CC Cluster node which states to send: by the DX
station's state (DXSTATE) or the spotter's (DOS), Pass or Reject. Ask reads
what the node has; other node types get a note.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

from engine.states import CALL_AREAS, STATES, WAS_BANDS, WAS_MODES

from .challenge import CARD, GREEN, ChallengeView, legend, pct

MIXED = "MIXED"
LABELS = {MIXED: "Mixed", "CW": "CW", "PHONE": "Phone", "DIGI": "Digital", **{b: b.upper() for b in WAS_BANDS}}
HINT = ft.Colors.ON_SURFACE_VARIANT
FILTER_BANDS = ("All", "160", "80", "60", "40", "30", "20", "17", "15", "12", "10", "6")


class StatesView(ChallengeView):
    COLS = (MIXED, *WAS_MODES, *WAS_BANDS)
    LABELS = LABELS
    NAME_HEAD, PREFIX_HEAD = "State", "Code"
    AWARD = "was"

    def __init__(self, logbook, cty, send_command: Callable[[str], None] | None = None,
                 connected: Callable[[], bool] | None = None, on_place: Callable[[str], None] | None = None):
        self.on_place = on_place or (lambda p: None)  # saves Settings.was_place
        self.place = ft.Dropdown(label="Count QSOs made from", width=260, dense=True, on_select=self._pick_place,
                                 tooltip="Like a LoTW WAS award account: WAS counts only QSOs you made from\n"
                                         "this call and state. QSOs that don't say where you were count everywhere.")
        self.send_command = send_command or (lambda c: None)
        self.connected = connected or (lambda: False)
        self.dialect = None  # app.dialects: set_dialect() as the node changes
        super().__init__(logbook, cty)
        self.goto_field.hint_text = "Go to: VT"
        self.goto_field.tooltip = "Type a state (VT) or a name (Verm): the list jumps there."
        for b in ("60m", "30m", "17m", "12m", "2m"):  # fits a laptop screen; tick them to see them
            self.band_boxes[b].value = False
            self.bands.remove(b)
        self._build_table()
        self.filter_panel = StateFilter(self)
        self.control.controls.insert(1, self.filter_panel.control)

    def _pick_place(self, e) -> None:
        p = self.place.value or ""
        if self.logbook is not None:
            self.logbook.was_place = p or None
        self.on_place(p)
        self.reload()
        e.page.update()

    def set_dialect(self, d) -> None:
        self.dialect = d
        self.filter_panel.show_for(d)

    # ------------------------------------------------------------ data

    def reload(self) -> None:
        self._entities = []
        lb = self.logbook
        if lb:
            for code, name in sorted(STATES.items(), key=lambda kv: kv[1]):
                have, worked, paper = set(), set(), set()
                for col in self.COLS:
                    m = lb.state_mark(code, "" if col == MIXED else col)
                    if m == "conf":
                        have.add(col)
                    elif m == "paper":
                        have.add(col)
                        paper.add(col)
                    if m:
                        worked.add(col)
                self._entities.append((name, code, have, worked, paper))
        self._build_summary()
        self._build_table()

    def _build_summary(self) -> None:
        if not self.logbook:
            self.summary.controls = [ft.Row([ft.Text("WAS", size=16, weight=ft.FontWeight.BOLD),
                                             ft.Text("No LoTW logbook yet: use Settings > Sync LoTW.")],
                                            spacing=20)]
            return
        total = len(STATES)
        counts = {c: sum(1 for r in self._entities if c in r[2]) for c in (MIXED, *WAS_MODES)}
        worked_only = sum(1 for r in self._entities if MIXED in r[3] and MIXED not in r[2])
        five = {"80m", "40m", "20m", "15m", "10m"}
        five_n = sum(1 for r in self._entities for b in five if b in r[2])
        dim = ft.TextStyle(size=12, color=HINT)

        def cell(c):
            n = counts[c]
            return ft.Container(ft.Column([
                ft.Text(spans=[ft.TextSpan(f"{LABELS[c]} ", style=ft.TextStyle(size=12, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"{n}/{total} · {pct(n, total)}", style=dim)]),
                ft.ProgressBar(value=n / total if total else 0, width=150, bar_height=5, color=GREEN,
                               bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.ON_SURFACE)),
            ], spacing=3, tight=True), width=170, tooltip=f"{LABELS[c]}: {n} of {total} states confirmed")

        places = self.logbook.was_places()
        self.place.options = [ft.DropdownOption(key="", text="Everywhere (all your QSOs)")] + [
            ft.DropdownOption(key=p, text=f"{p.partition('/')[0] or '?'} in {p.partition('/')[2]}  ({n} states)")
            for p, n in places]
        self.place.value = self.logbook.was_place or ""
        self.place.visible = bool(places)
        mixed = counts[MIXED]
        no_states = not (self.logbook.state_confirmed or self.logbook.state_worked)
        self.summary.controls = [
            ft.Row([
                ft.Text(spans=[ft.TextSpan("WAS  ", style=ft.TextStyle(size=16, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"{mixed}/{total} ", style=ft.TextStyle(size=14, weight=ft.FontWeight.BOLD)),
                               ft.TextSpan(f"({pct(mixed, total)})", style=ft.TextStyle(size=13, color=GREEN)),
                               *([ft.TextSpan(f"  +{worked_only} worked",
                                              style=ft.TextStyle(size=13, color=ft.Colors.TERTIARY))]
                                 if worked_only else []),
                               ft.TextSpan(f"   5BWAS {five_n}/250", style=dim)]),
                legend(self.logbook.was()["paper"]),
                self.place,
            ], wrap=True, spacing=24, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([cell(c) for c in (MIXED, *WAS_MODES)], spacing=10, scroll=ft.ScrollMode.AUTO),
            *([ft.Text("No states yet. LoTW sends them with each confirmation: in Sync LoTW, tick Full "
                       "download once to get the ones you already have. Your logger's ADIF import "
                       "adds worked states and paper cards.", size=12, color=ft.Colors.TERTIARY)]
              if no_states else []),
        ]


class StateFilter:
    """The node's state filter, laid out like CC User's State tab."""

    def __init__(self, view: StatesView):
        self.view = view
        self.node: dict[tuple[str, str], tuple[str, frozenset]] = {}  # (which, band): what the node said
        self.band = ft.Dropdown(label="Band", value="All", width=110, dense=True, on_select=self._show_stored,
                                options=[ft.DropdownOption(key=b, text=b) for b in FILTER_BANDS],
                                tooltip="The node keeps a state filter for all bands and one for each band")
        self.which = ft.RadioGroup(value="dx", on_change=self._show_stored, content=ft.Column([
            ft.Radio(value="dx", label="DX State (the spotted station)"),
            ft.Radio(value="spotter", label="Spotter State (where it was heard)"),
        ], spacing=0, tight=True))
        self.action = ft.RadioGroup(value="pass", content=ft.Row([
            ft.Radio(value="pass", label="Pass"), ft.Radio(value="reject", label="Reject"),
        ], spacing=8, tight=True))
        self.boxes: dict[str, ft.Checkbox] = {}
        cols = []
        for area, codes in CALL_AREAS:
            for c in codes:
                self.boxes[c] = ft.Checkbox(label=c, value=False, scale=0.9)
            for i in range(0, len(codes), 8):  # VE's 13 in two columns, as CC User has them
                head = (ft.TextButton(content=ft.Text(area, weight=ft.FontWeight.BOLD), on_click=self._area(codes),
                                      tooltip=f"Tick or untick all of {area}") if i == 0 else ft.Container(height=40))
                cols.append(ft.Column([head, *[ft.Container(self.boxes[c], width=64, height=26)
                                               for c in codes[i:i + 8]]],
                                      spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.START))
        self.note = ft.Text("", size=12, color=HINT)
        self.body = ft.Column([
            ft.Row(cols, spacing=4, vertical_alignment=ft.CrossAxisAlignment.START, wrap=True),
            ft.Row([ft.Text("Filter type", size=12, color=HINT), self.which,
                    ft.Container(width=16), self.band, self.action,
                    ft.Button(content=ft.Text("Ask"), icon=ft.Icons.DOWNLOAD, on_click=self._ask,
                              tooltip="Read this filter from the node"),
                    ft.Button(content=ft.Text("Tell"), icon=ft.Icons.UPLOAD, on_click=self._tell,
                              tooltip="Send the ticked states to the node (none ticked: the filter off)"),
                    ft.TextButton(content=ft.Text("Clear"), on_click=self._clear),
                    self.note],
                   spacing=10, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text("Pass: the node sends only spots of the ticked states (with DX State) or heard in them "
                    "(with Spotter State). Reject: everything except those. Spots from outside the US and "
                    "Canada are left alone. All is for every band; a band's own filter is for that band only.",
                    size=12, color=HINT),
        ], spacing=6, visible=False)
        self.other = ft.Text("", size=12, color=HINT, visible=False)
        self.toggle = ft.TextButton(content=ft.Text("State filter on your node"), icon=ft.Icons.EXPAND_MORE,
                                    on_click=self._toggle,
                                    tooltip="Tell your CC Cluster node which states to send (like CC User's State tab)")
        self.control = ft.Container(ft.Column([ft.Row([self.toggle, self.other], spacing=12,
                                                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                                               self.body], spacing=4, tight=True),
                                    bgcolor=CARD, border_radius=8, padding=ft.Padding(8, 2, 12, 6))

    # ------------------------------------------------------------ node type

    def show_for(self, d) -> None:
        ok = d is None or d.state_filter
        self.toggle.disabled = not ok
        self.other.visible = not ok
        if not ok:
            self.body.visible = False
            self.other.value = (f"{d.name} nodes have their own state filters: see the Commands to try "
                                "on Cluster Log. This one is for CC Cluster nodes.")

    # ------------------------------------------------------------ the node's answer (Dialect.read)

    def show_reply(self, reply) -> None:
        """The node's answer to Ask, one line per band: kept, and shown when it's
        the filter and band picked here."""
        band = reply.filter_band or "All"
        self.node[(reply.which, band)] = (reply.action, frozenset(reply.slots))
        if (reply.which, band) == (self.which.value, self.band.value):
            self._apply(reply.which, band)

    def _apply(self, which: str, band: str) -> None:
        action, codes = self.node.get((which, band), ("off", frozenset()))
        for c, box in self.boxes.items():
            box.value = c in codes
        if action in ("pass", "reject"):
            self.action.value = action
        what = "DX State" if which == "dx" else "Spotter State"
        where = "all bands" if band == "All" else f"{band}m"
        if (which, band) not in self.node:
            self.note.value = f"{what}, {where}: press Ask to read it from the node"
        else:
            self.note.value = (f"{what} filter, {where}: off on the node" if action == "off" else
                               f"{what} filter, {where}: {action} {', '.join(sorted(codes))}")

    def _show_stored(self, e) -> None:
        self._apply(self.which.value, self.band.value or "All")
        e.page.update()

    # ------------------------------------------------------------ events

    def _d(self):
        return self.view.dialect

    def _toggle(self, e) -> None:
        self.body.visible = not self.body.visible
        self.toggle.icon = ft.Icons.EXPAND_LESS if self.body.visible else ft.Icons.EXPAND_MORE
        e.page.update()

    def _area(self, codes):
        def click(e):
            on = not all(self.boxes[c].value for c in codes)
            for c in codes:
                self.boxes[c].value = on
            e.page.update()
        return click

    def _clear(self, e) -> None:
        for box in self.boxes.values():
            box.value = False
        self.note.value = "Cleared here: Tell to turn the node's filter off"
        e.page.update()

    def _ask(self, e) -> None:
        d = self._d()
        if not self.view.connected():
            self.note.value = "Not connected"
        elif d is not None and d.ask_states(self.which.value):
            self.view.send_command(d.ask_states(self.which.value))
            self.note.value = "Asked the node (its answer is on Cluster Log too)"
        e.page.update()

    def _tell(self, e) -> None:
        d = self._d()
        if not self.view.connected():
            self.note.value = "Not connected"
            e.page.update()
            return
        picked = {c for c, b in self.boxes.items() if b.value}
        cmds = (d.tell_states(self.which.value, self.action.value, picked, self.band.value or "All")
                if d is not None else [])
        for c in cmds:
            self.view.send_command(c)
        if cmds and d is not None:
            self.view.send_command(d.ask_states(self.which.value))  # read it back
        self.note.value = f"Sent: {'; '.join(cmds)}" if cmds else "This node has no state filter here"
        e.page.update()
