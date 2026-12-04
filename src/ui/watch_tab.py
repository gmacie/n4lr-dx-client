"""Watch tab: one list of calls to watch, each with its own bands and a
Voice tick.

Calls (wildcards * and ? allowed) with All or chosen bands, then a table
with a check box per band, a Voice check box and a delete button.
Without Voice a call highlights red (the Watch trigger); with Voice it
highlights purple and is spoken (the Voice trigger). Edits are applied
and saved at once.
"""

from __future__ import annotations

import threading
from typing import Callable

import flet as ft

from app import watchlist as W
from app.controller import Controller

CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
MARK_W, CALL_W, BAND_W, VOICE_W, DEL_W = 22, 140, 52, 64, 40


class WatchTab:
    def __init__(self, ctl: Controller, on_changed: Callable[[], None], speaker=None):
        self.ctl, self.on_changed, self.speaker = ctl, on_changed, speaker
        self._lock = threading.Lock()  # clicks can arrive on several threads at once
        self._marks: dict[str, ft.Container] = {}
        # the Add row's choices, kept from their own change events
        self._add_voice = False
        self._add_bands: set[str] = set()
        self.f_call = ft.TextField(hint_text="Call, or VP8* etc.", width=240, dense=True,
                                   capitalization=ft.TextCapitalization.CHARACTERS, on_submit=self._add)
        self.f_voice = ft.Checkbox(label="Voice", value=False, on_change=self._voice_pick)
        self.f_all = ft.Checkbox(label="All bands", value=True, on_change=self._all_changed)
        self.f_bands = {b: ft.Checkbox(label=b, value=False, disabled=True,
                                       on_change=lambda e, band=b: self._band_pick(band, e))
                        for b in W.BANDS}
        self.err = ft.Text("", color=ft.Colors.RED_300, size=12)
        self.count = ft.Text("", size=12, color=ft.Colors.GREY_400)
        self.rows = ft.Column(spacing=0)

        def legend(trigger_id, text):
            return ft.Row([ft.Container(width=12, height=12, bgcolor=self._color(trigger_id), border_radius=3),
                           ft.Text(text, size=12, color=ft.Colors.GREY_400)], spacing=6, tight=True)

        header = ft.Row(
            [ft.Container(width=MARK_W), ft.Container(ft.Text("Call", weight=ft.FontWeight.BOLD), width=CALL_W)]
            + [ft.Container(ft.Text(b, weight=ft.FontWeight.BOLD, size=12), width=BAND_W,
                            alignment=ft.Alignment.CENTER) for b in W.BANDS]
            + [ft.Container(ft.Text("Voice", weight=ft.FontWeight.BOLD, size=12), width=VOICE_W,
                            alignment=ft.Alignment.CENTER), ft.Container(width=DEL_W)], spacing=0)

        self.control = ft.Column([ft.Container(ft.Column([
            ft.Row([ft.Text("Watch list", size=18, weight=ft.FontWeight.BOLD), self.count],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
            ft.Row([ft.Text("Spots of these calls are highlighted and always shown, whatever the band filter "
                            "on Live Spots.", size=12, color=ft.Colors.GREY_400),
                    legend("watch", "watch"), legend("voice", "watch + voice (spoken)")], spacing=16),
            ft.Row([self.f_call, self.f_voice,
                    ft.Button(content=ft.Text("Add"), icon=ft.Icons.ADD, on_click=self._add),
                    ft.Container(expand=True),
                    ft.TextButton(content=ft.Text("Test voice"), icon=ft.Icons.RECORD_VOICE_OVER,
                                  on_click=self._test_voice)],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=12),
            ft.Row([self.f_all] + list(self.f_bands.values()), spacing=0, scroll=ft.ScrollMode.AUTO),
            self.err,
            ft.Container(ft.Column([
                ft.Container(header, padding=ft.Padding(10, 6, 10, 6),
                             bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.ON_SURFACE)),
                self.rows], spacing=0), border=ft.Border.all(1, DIVIDER), border_radius=6),
        ], spacing=8), bgcolor=CARD, border_radius=10, padding=16)], scroll=ft.ScrollMode.AUTO, expand=True)
        self.rebuild()

    # ------------------------------------------------------------ data

    def _trigger(self, tid: str):
        return next(t for t in self.ctl.triggers if t.id == tid)

    def _color(self, tid: str):
        return Controller.trigger_color(self._trigger(tid)) or ft.Colors.GREY_600

    def _entries(self) -> list[dict]:
        return W.unified(self._trigger("watch"), self._trigger("voice"))

    def _store(self, entries: list[dict]) -> None:
        watch_e, voice_e = W.split(entries)
        self.ctl.replace_trigger(W.with_entries(self._trigger("watch"), watch_e))
        self.ctl.replace_trigger(W.with_entries(self._trigger("voice"), voice_e))

    def _save(self, entries: list[dict]) -> None:
        """Store and redraw the table: for adding and removing calls."""
        self._store(entries)
        self.rebuild()
        self.on_changed()

    def _save_in_place(self, entries: list[dict]) -> None:
        """Store a tick without redrawing the table. Redrawing on every
        click lost clicks made while it was redrawing, so the box the user
        clicked already shows the right state; only the colour marker and
        the count change."""
        self._store(entries)
        for e in entries:
            mark = self._marks.get(e["call"])
            if mark is not None:
                mark.bgcolor = self._color("voice" if e["voice"] else "watch")
        self._update_count(entries)
        self.on_changed()

    # ------------------------------------------------------------ view

    def _update_count(self, entries: list[dict]) -> None:
        n_voice = sum(e["voice"] for e in entries)
        off = [t.name for t in (self._trigger("watch"), self._trigger("voice"))
               if not t.enabled and W.entries_of(t)]
        self.count.value = (f"{len(entries)} call{'s' if len(entries) != 1 else ''}, {n_voice} with voice"
                            + (f"  ({' and '.join(off)} turned off on Live Spots)" if off else ""))

    def rebuild(self) -> None:
        entries = self._entries()
        self._update_count(entries)
        self._marks = {}
        if not entries:
            self.rows.controls = [ft.Container(ft.Text("No calls yet", color=ft.Colors.GREY_500),
                                               padding=ft.Padding(10, 8, 10, 8))]
            return
        rows = []
        for e in entries:
            on = set(e["bands"]) if e["bands"] else set(W.BANDS)
            mark = self._color("voice" if e["voice"] else "watch")
            square = ft.Container(width=12, height=12, bgcolor=mark, border_radius=3)
            self._marks[e["call"]] = square
            cells = [ft.Container(ft.Row([square], tight=True), width=MARK_W),  # Row: keeps it a square
                     ft.Container(ft.Text(e["call"], weight=ft.FontWeight.BOLD), width=CALL_W)]
            for b in W.BANDS:
                cells.append(ft.Container(
                    ft.Checkbox(value=b in on, on_change=lambda ev, c=e["call"], band=b: self._toggle(c, band, ev)),
                    width=BAND_W, alignment=ft.Alignment.CENTER))
            cells.append(ft.Container(
                ft.Checkbox(value=e["voice"], tooltip="Speak spots of this call",
                            on_change=lambda ev, c=e["call"]: self._voice(c, ev)),
                width=VOICE_W, alignment=ft.Alignment.CENTER))
            cells.append(ft.Container(ft.IconButton(icon=ft.Icons.CLOSE, icon_size=16, icon_color=ft.Colors.RED_400,
                                                    tooltip=f"Remove {e['call']}",
                                                    on_click=lambda ev, c=e["call"]: self._remove(c)), width=DEL_W))
            rows.append(ft.Container(ft.Row(cells, spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                                     padding=ft.Padding(10, 0, 10, 0),
                                     border=ft.Border(bottom=ft.BorderSide(1, DIVIDER))))
        self.rows.controls = rows

    # ------------------------------------------------------------ events

    def _voice_pick(self, e) -> None:
        self._add_voice = bool(e.control.value)

    def _band_pick(self, band: str, e) -> None:
        (self._add_bands.add if e.control.value else self._add_bands.discard)(band)

    def _test_voice(self, e) -> None:
        if self.speaker is None or not self.speaker.available:
            self.err.value = "No voice found on this computer"
            return
        self.err.value = ""
        self.speaker.say("Voice alerts are working. V P 8 P J on 20 meters")

    def _all_changed(self, e) -> None:
        for cb in self.f_bands.values():
            cb.disabled = bool(self.f_all.value)
            if self.f_all.value:
                cb.value = False
        if self.f_all.value:
            self._add_bands.clear()

    def _add(self, e) -> None:
        with self._lock:
            self._add_locked()

    def _add_locked(self) -> None:
        call = W.normalise_call(self.f_call.value)
        if call is None:
            self.err.value = "Enter a callsign (letters, digits, / and the wildcards * ?)"
            return
        bands = [] if self.f_all.value else [b for b in W.BANDS if b in self._add_bands or self.f_bands[b].value]
        if not self.f_all.value and not bands:
            self.err.value = "Tick All bands or at least one band"
            return
        self.err.value = ""
        self.f_call.value = ""
        voice = self._add_voice or bool(self.f_voice.value)
        self._save(W.add_entry(self._entries(), call, bands, voice))
        self.f_voice.value = self._add_voice = False  # each new call starts without voice

    def _remove(self, call: str) -> None:
        with self._lock:
            self._save([x for x in self._entries() if x["call"] != call])

    def _toggle(self, call: str, band: str, ev) -> None:
        with self._lock:
            entries = W.set_band(self._entries(), call, band, bool(ev.control.value))
            self._save_in_place(entries)
            e = next(x for x in entries if x["call"] == call)
            ev.control.value = not e["bands"] or band in e["bands"]  # the last band can't be unticked

    def _voice(self, call: str, ev) -> None:
        with self._lock:
            self._save_in_place(W.set_voice(self._entries(), call, bool(ev.control.value)))
