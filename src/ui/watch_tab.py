"""Watch tab: one list of calls to watch, each with its own bands and a
Voice tick.

Calls (wildcards * and ? allowed) with All or chosen bands, then a table
with a check box per band, a Voice check box and a delete button.
Every call highlights yellow (the Watch trigger); with Voice ticked it is
also spoken (the Voice trigger). Edits are applied and saved at once.
"""

from __future__ import annotations

import threading
from typing import Callable

import flet as ft

from app import watchlist as W
from app.controller import Controller

CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
CALL_W, BAND_W, VOICE_W, HIST_W, PHONE_W, DEL_W = 140, 52, 64, 64, 64, 40
PHONE_TIP = "Send spots of this call to your phone (Settings > Notifications)"


class WatchTab:
    def __init__(self, ctl: Controller, on_changed: Callable[[], None], speaker=None,
                 node_off: set[str] | None = None):
        self.ctl, self.on_changed, self.speaker = ctl, on_changed, speaker
        self.node_off: set[str] = set(node_off or ())  # bands the cluster node doesn't send: no column
        self._lock = threading.Lock()  # clicks can arrive on several threads at once
        # the Add row's choices, kept from their own change events
        self._add_voice = False
        self._add_history = False
        self._add_phone = False
        self._add_bands: set[str] = set()
        self.f_call = ft.TextField(hint_text="Calls: VP8PJ, 3Y0J, VP8* ...", width=300, dense=True,
                                   tooltip="One or more calls, separated by spaces or commas",
                                   capitalization=ft.TextCapitalization.CHARACTERS, on_submit=self._add)
        self.f_voice = ft.Checkbox(label="Voice", value=False, on_change=self._voice_pick)
        self.f_history = ft.Checkbox(label="History", value=False, on_change=self._history_pick,
                                     tooltip="Save every spot of these calls (History tab)")
        self.f_phone = ft.Checkbox(label="Phone", value=False, on_change=self._phone_pick,
                                   tooltip="Send spots of these calls to your phone (Settings > Notifications)")
        self.f_all = ft.Checkbox(label="All bands", value=True, on_change=self._all_changed)
        self.f_bands = {b: ft.Checkbox(label=b, value=False, disabled=True,
                                       on_change=lambda e, band=b: self._band_pick(band, e))
                        for b in W.BANDS}
        self.err = ft.Text("", color=ft.Colors.ERROR, size=12)
        self.count = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.rows = ft.Column(spacing=0)

        self.header = ft.Row(spacing=0)
        for b, cb in self.f_bands.items():
            cb.visible = b not in self.node_off

        self.control = ft.Column([ft.Container(ft.Column([
            ft.Row([ft.Text("Watch list", size=18, weight=ft.FontWeight.BOLD), self.count],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
            ft.Text("Spots of these calls are highlighted yellow and always shown, whatever the band filter "
                    "on Live Spots. Tick Voice to have them spoken too, History to save every spot "
                    "of the call (see the History tab), and Phone to have them sent to your phone "
                    "(Settings > Notifications).", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Row([self.f_call, self.f_voice, self.f_history, self.f_phone,
                    ft.Button(content=ft.Text("Add"), icon=ft.Icons.ADD, on_click=self._add),
                    ft.Container(expand=True),
                    ft.TextButton(content=ft.Text("Test voice"), icon=ft.Icons.RECORD_VOICE_OVER,
                                  on_click=self._test_voice)],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=12),
            ft.Row([self.f_all] + list(self.f_bands.values()), spacing=0, scroll=ft.ScrollMode.AUTO),
            self.err,
            ft.Container(ft.Column([
                ft.Container(self.header, padding=ft.Padding(10, 6, 10, 6),
                             bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.ON_SURFACE)),
                self.rows], spacing=0), border=ft.Border.all(1, DIVIDER), border_radius=6),
        ], spacing=8), bgcolor=CARD, border_radius=10, padding=16)], scroll=ft.ScrollMode.AUTO, expand=True)
        self.rebuild()

    # ------------------------------------------------------------ data

    def _trigger(self, tid: str):
        return next(t for t in self.ctl.triggers if t.id == tid)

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
        self._update_count(entries)
        self.on_changed()

    # ------------------------------------------------------------ view

    def _update_count(self, entries: list[dict]) -> None:
        n_voice = sum(e["voice"] for e in entries)
        n_hist = sum(bool(e.get("history")) for e in entries)
        n_phone = sum(bool(e.get("phone")) for e in entries)
        self.count.value = (f"{len(entries)} call{'s' if len(entries) != 1 else ''}, {n_voice} with voice, "
                            f"{n_hist} with history, {n_phone} to phone")

    def _shown(self) -> list[str]:
        return [b for b in W.BANDS if b not in self.node_off]

    def set_node_off(self, bands: set[str]) -> None:
        """Bands the cluster node doesn't send (Settings > Cluster node): no
        column for them. A call keeps its setting for them, in case they're
        turned back on."""
        self.node_off = set(bands)
        for b, cb in self.f_bands.items():
            cb.visible = b not in self.node_off
        self.rebuild()

    def rebuild(self) -> None:
        self.header.controls = (
            [ft.Container(ft.Text("Call", weight=ft.FontWeight.BOLD), width=CALL_W)]
            + [ft.Container(ft.Text(b, weight=ft.FontWeight.BOLD, size=12), width=BAND_W,
                            alignment=ft.Alignment.CENTER) for b in self._shown()]
            + [ft.Container(ft.Text("Voice", weight=ft.FontWeight.BOLD, size=12), width=VOICE_W,
                            alignment=ft.Alignment.CENTER),
               ft.Container(ft.Text("History", weight=ft.FontWeight.BOLD, size=12), width=HIST_W,
                            alignment=ft.Alignment.CENTER,
                            tooltip="Save every spot of the call in data/history/watch (History tab)"),
               ft.Container(ft.Text("Phone", weight=ft.FontWeight.BOLD, size=12), width=PHONE_W,
                            alignment=ft.Alignment.CENTER, tooltip=PHONE_TIP),
               ft.Container(width=DEL_W)])
        entries = self._entries()
        self._update_count(entries)
        if not entries:
            self.rows.controls = [ft.Container(ft.Text("No calls yet", color=ft.Colors.OUTLINE),
                                               padding=ft.Padding(10, 8, 10, 8))]
            return
        rows = []
        for e in entries:
            on = set(e["bands"]) if e["bands"] else set(W.BANDS)
            cells = [ft.Container(ft.Text(e["call"], weight=ft.FontWeight.BOLD), width=CALL_W)]
            for b in self._shown():
                cells.append(ft.Container(
                    ft.Checkbox(value=b in on, on_change=lambda ev, c=e["call"], band=b: self._toggle(c, band, ev)),
                    width=BAND_W, alignment=ft.Alignment.CENTER))
            cells.append(ft.Container(
                ft.Checkbox(value=e["voice"], tooltip="Speak spots of this call",
                            on_change=lambda ev, c=e["call"]: self._voice(c, ev)),
                width=VOICE_W, alignment=ft.Alignment.CENTER))
            cells.append(ft.Container(
                ft.Checkbox(value=bool(e.get("history")), tooltip="Save every spot of this call (History tab)",
                            on_change=lambda ev, c=e["call"]: self._history(c, ev)),
                width=HIST_W, alignment=ft.Alignment.CENTER))
            cells.append(ft.Container(
                ft.Checkbox(value=bool(e.get("phone")), tooltip=PHONE_TIP,
                            on_change=lambda ev, c=e["call"]: self._phone(c, ev)),
                width=PHONE_W, alignment=ft.Alignment.CENTER))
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

    def _history_pick(self, e) -> None:
        self._add_history = bool(e.control.value)

    def _phone_pick(self, e) -> None:
        self._add_phone = bool(e.control.value)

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
        calls, bad = W.split_calls(self.f_call.value)
        if not calls:
            self.err.value = ("Enter one or more callsigns (letters, digits, / and the wildcards * ?)"
                              + (f": {' '.join(bad)} isn't one" if bad else ""))
            return
        bands = [] if self.f_all.value else [b for b in W.BANDS if b in self._add_bands or self.f_bands[b].value]
        if not self.f_all.value and not bands:
            self.err.value = "Tick All bands or at least one band"
            return
        voice = self._add_voice or bool(self.f_voice.value)
        history = self._add_history or bool(self.f_history.value)
        phone = self._add_phone or bool(self.f_phone.value)
        entries = self._entries()
        for call in calls:  # all with the same bands, voice, history and phone choice
            entries = W.add_entry(entries, call, bands, voice, history, phone)
        self._save(entries)
        # anything that wasn't a callsign stays in the box, to be fixed
        self.f_call.value = " ".join(bad)
        self.err.value = f"Not added (not a callsign): {' '.join(bad)}" if bad else ""
        self.f_voice.value = self._add_voice = False  # each new call starts without voice
        self.f_history.value = self._add_history = False
        self.f_phone.value = self._add_phone = False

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

    def _history(self, call: str, ev) -> None:
        with self._lock:
            self._save_in_place(W.set_history(self._entries(), call, bool(ev.control.value)))

    def _phone(self, call: str, ev) -> None:
        with self._lock:
            self._save_in_place(W.set_phone(self._entries(), call, bool(ev.control.value)))
