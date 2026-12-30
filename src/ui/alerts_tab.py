"""Alarms tab: the user's own alarms (HamAlert-style triggers; called
"alerts" in the code and in alerts.json, shown as "Alarms" since 0.9.14 so
the tab isn't confused with the Alerts column, which names every kind).

Left: the alerts in priority order, each with an on/off switch, colour,
name and a one-line summary, plus move up/down, copy and delete.
Right: the editor for the selected alert. Save applies it at once.

The built-in highlights (Watch, Voice, Challenge, FFMA, VUCC) are not
listed here: Watch / Voice are edited on the Watch tab and FFMA / VUCC
are switched in Settings.
"""

from __future__ import annotations

import copy
from typing import Callable

import flet as ft

from app import alerts as A
from app import entity_search as ES
from app.controller import Controller

CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
HINT = ft.Colors.ON_SURFACE_VARIANT


def _section(title: str) -> ft.Text:
    return ft.Text(title, size=13, weight=ft.FontWeight.BOLD, color=ft.Colors.PRIMARY)


class CheckGroup:
    """A row of check boxes for a list of values; nothing ticked = any."""

    def __init__(self, values, labels=None):
        labels = labels or {}
        self.boxes = {v: ft.Checkbox(label=labels.get(v, v), value=False,
                                     visual_density=ft.VisualDensity.COMPACT) for v in values}
        # no wrap: inside a scrolling column a wrapping row stacks one per line
        self.control = ft.Row(list(self.boxes.values()), spacing=0, scroll=ft.ScrollMode.AUTO)

    def get(self) -> list:
        return [v for v, cb in self.boxes.items() if cb.value]

    def set(self, chosen) -> None:
        chosen = set(chosen)
        for v, cb in self.boxes.items():
            cb.value = v in chosen


class AlertsTab:
    def __init__(self, ctl: Controller, on_changed: Callable[[], None],
                 entity_items: list[ES.EntityItem], speaker=None,
                 call_lookup: Callable[[str], int | None] | None = None):
        """entity_items: the DXCC entities for the search box; call_lookup turns a
        full callsign into its DXCC code (from CTY.DAT)."""
        self.ctl, self.on_changed, self.speaker = ctl, on_changed, speaker
        self.entity_items, self.call_lookup = entity_items, call_lookup
        self.entity_label = {i.code: i.label for i in entity_items}
        self.forms: list[A.AlertForm] = A.user_forms(list(ctl.triggers))
        self.selected: int | None = None  # index into self.forms; None = nothing open
        self.editing: A.AlertForm | None = None
        self.entities: list[int] = []

        # ------------------------------------------------ list (left)
        self.list = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        left = ft.Container(ft.Column([
            ft.Row([ft.Column([ft.Text("Alarms", size=18, weight=ft.FontWeight.BOLD),
                               ft.Text("(local)", size=12, color=ft.Colors.TERTIARY)], spacing=0,
                              tooltip="Alarms work in this app only: they don't change what the cluster sends."),
                    ft.Container(expand=True),
                    ft.Button(content=ft.Text("New alarm"), icon=ft.Icons.ADD, on_click=self._new)]),
            ft.Text("Higher in the list wins the row colour when a spot matches more than one alarm. "
                    "Any ATNO comes first, then Watch / Voice; Challenge, FFMA and VUCC last.", size=12, color=HINT),
            ft.Container(self.list, border=ft.Border.all(1, DIVIDER), border_radius=6, expand=True),
        ], spacing=8, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=470, bgcolor=CARD, border_radius=10, padding=16)

        # ------------------------------------------------ editor (right)
        self.f_name = ft.TextField(label="Alarm name", width=320, dense=True)
        self.f_enabled = ft.Switch(label="On", value=True)
        self.f_calls = ft.TextField(label="DX calls", hint_text="VP8*, 3Y0J, *ABC  (blank = any call)",
                                    width=420, dense=True, capitalization=ft.TextCapitalization.CHARACTERS)
        self.f_not_calls = ft.TextField(label="Not these calls", hint_text="D2UY  (also hides D2UY/P, EA8/D2UY)",
                                        width=420, dense=True, capitalization=ft.TextCapitalization.CHARACTERS)
        self.f_not_prefixes = ft.TextField(label="Not these prefixes", hint_text="5H, CN, CT3, EA8",
                                           width=420, dense=True, capitalization=ft.TextCapitalization.CHARACTERS)
        self.f_entity = ft.TextField(label="DXCC entities", width=420, dense=True,
                                     hint_text="Type a prefix or country: VP8, Falk, 5H, VE3...",
                                     prefix_icon=ft.Icons.SEARCH, on_change=self._entity_search,
                                     on_submit=self._entity_first)
        self.entity_count = ft.Text("", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.PRIMARY)
        self.entity_results = ft.Column(spacing=0)
        self.entity_box = ft.Container(self.entity_results, width=420, visible=False, border_radius=6,
                                       border=ft.Border.all(1, DIVIDER),
                                       bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.ON_SURFACE))
        self.entity_chips = ft.Row(spacing=6, run_spacing=6, wrap=True, width=900)  # width lets it wrap
        self.g_dx_cont = CheckGroup(A.CONTINENTS)
        self.g_bands = CheckGroup(A.BANDS)
        self.g_modes = CheckGroup(list(A.MODE_CHOICES))
        self.g_needs = CheckGroup(list(A.NEED_CHOICES.values()), {v: k for k, v in A.NEED_CHOICES.items()})
        self.g_sp_cont = CheckGroup(A.CONTINENTS)
        # the Any / Human / RBN choice was taken off the form in 0.9.21; an alarm
        # that already had one keeps it when it's edited and saved
        self._source = "any"
        self.f_cq = ft.TextField(label="DX CQ zones", hint_text="e.g. 3, 4, 14-16  (blank = any)", width=260,
                                 dense=True)
        self.f_grid = ft.TextField(label="DX grid squares", hint_text="e.g. EM50, FN, IO9?  (blank = any)",
                                   width=260, dense=True, capitalization=ft.TextCapitalization.CHARACTERS)
        self.f_states = ft.TextField(label="DX US states / VE provinces", hint_text="e.g. VT, NH, ND  (blank = any)",
                                     width=260, dense=True, capitalization=ft.TextCapitalization.CHARACTERS)
        self.f_time_from = ft.TextField(label="From (UTC)", hint_text="2200", width=130, dense=True,
                                        keyboard_type=ft.KeyboardType.NUMBER)
        self.f_time_to = ft.TextField(label="To (UTC)", hint_text="0600", width=130, dense=True,
                                      keyboard_type=ft.KeyboardType.NUMBER)
        self.f_words = ft.TextField(label="Comment contains any of", hint_text="UP, QSX, SPLIT", width=420,
                                    dense=True, capitalization=ft.TextCapitalization.CHARACTERS)

        self.color = A.PALETTE["Green"]
        self.swatches = ft.Row(spacing=8)
        self.f_bold = ft.Checkbox(label="Bold", value=False)
        self.f_show = ft.Checkbox(label="Show even if its band is unticked on Live Spots", value=True)
        self.f_voice = ft.Checkbox(label="Speak it", value=False)
        self.f_history = ft.Checkbox(label="Save its spots to history", value=False,
                                     tooltip="Every spot this alarm catches goes in data/history/alarm,\n"
                                             "one file per call (see the History tab)")
        self.f_notify = ft.Checkbox(label="Send to phone", value=False,
                                    tooltip="Telegram or ntfy: set them up in Settings > Notifications.\n"
                                            "The same call on the same band goes at most once per the\n"
                                            "repeat time set there.")
        self.f_voice_text = ft.TextField(label="Say", value="{call} on {band}", width=260, dense=True,
                                         hint_text="{call} {band} {mode} {freq}")
        self.f_repeat = ft.TextField(label="Repeat after (minutes)", value="10", width=170, dense=True,
                                     keyboard_type=ft.KeyboardType.NUMBER)
        self.err = ft.Text("", color=ft.Colors.ERROR, size=12)

        self.editor_body = ft.Column([
            ft.Container(height=4),  # room for the name field's floating label
            ft.Row([self.f_name, self.f_enabled], spacing=20, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text("A spot sets off the alarm when it matches every part you fill in. Inside one part, any ticked "
                    "choice matches; nothing ticked means any.", size=12, color=HINT),
            _section("DX station"),
            self.f_calls,
            ft.Row([self.f_entity, self.entity_count], spacing=14,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.entity_box,
            self.entity_chips,
            ft.Row([self.f_not_calls, self.f_not_prefixes], spacing=12, wrap=False),
            _section("Continents"),
            ft.Text("DX continent", size=12, color=HINT), self.g_dx_cont.control,
            ft.Text("Spotter continent (where it was heard)", size=12, color=HINT), self.g_sp_cont.control,
            _section("Band and mode"),
            self.g_bands.control,
            self.g_modes.control,
            ft.Row([self.f_cq, ft.Text("The DX station's CQ zone (from CTY.DAT). Ranges like 14-16 work.",
                                       size=12, color=HINT)], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.f_grid, ft.Text("Grid starts with: EM50, or EM for the whole field. Only spots that "
                                         "carry a grid can match (CC Cluster, FT8 skimmers).",
                                         size=12, color=HINT, expand=True)], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            _section("Time (UTC)"),
            ft.Row([self.f_time_from, self.f_time_to,
                    ft.Text("Blank = any time. A window can cross midnight, e.g. 2200 to 0600.",
                            size=12, color=HINT)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            _section("Needed for me (from your LoTW log)"),
            self.g_needs.control,
            _section("Comment"),
            self.f_words,
            _section("US state"),
            ft.Row([self.f_states, ft.Text("The DX station's state or province, two letters. Only spots "
                                           "that carry one can match (CC Cluster's spots do).",
                                           size=12, color=HINT, expand=True)], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            _section("When it matches"),
            ft.Row([ft.Text("Colour", size=12, color=HINT), self.swatches], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.f_bold, self.f_show, self.f_history, self.f_notify], spacing=20, wrap=True),
            ft.Row([self.f_voice, self.f_voice_text, self.f_repeat,
                    ft.IconButton(icon=ft.Icons.VOLUME_UP, tooltip="Hear it", on_click=self._hear)],
                   spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text("Speaking (and the repeat limit) applies per call, band and mode.", size=12, color=HINT),
            self.err,
            ft.Row([ft.Button(content=ft.Text("Save"), icon=ft.Icons.SAVE, on_click=self._save),
                    ft.TextButton(content=ft.Text("Cancel"), on_click=self._cancel)], spacing=12),
        ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)
        self.placeholder = ft.Column([
            ft.Text("No alarm selected", size=16, weight=ft.FontWeight.BOLD),
            ft.Text("Click an alarm on the left to change it, or New alarm to make one.\n\n"
                    "Examples: VP8* on any band; new band DXCC on 160m CW spotted from NA; "
                    "6m, DX in Africa, spotter in NA, not D2UY, not prefixes 5H CN CT3 EA8; comment contains QSX.", color=HINT)], spacing=10)
        self.right = ft.Container(self.placeholder, bgcolor=CARD, border_radius=10, padding=16, expand=True)

        self.control = ft.Row([left, self.right], spacing=12, expand=True,
                              vertical_alignment=ft.CrossAxisAlignment.STRETCH)
        self._draw_swatches()
        self.rebuild()

    # ------------------------------------------------------------ list

    def rebuild(self) -> None:
        if not self.forms:
            self.list.controls = [ft.Container(ft.Text("No alarms yet: click New alarm", color=ft.Colors.OUTLINE),
                                               padding=12)]
            return
        rows = []
        for i, f in enumerate(self.forms):
            sel = i == self.selected
            rows.append(ft.Container(ft.Row([
                ft.Switch(value=f.enabled, scale=0.8, tooltip="On / off",
                          on_change=lambda e, i=i: self._toggle(i, e)),
                ft.Container(width=14, height=14, bgcolor=f.color, border_radius=3),
                ft.Column([ft.Text(f.name, weight=ft.FontWeight.BOLD, no_wrap=True,
                                   color=None if f.enabled else ft.Colors.OUTLINE),
                           ft.Text(f.summary(lambda c: self.entity_label.get(c, str(c)).split(" ")[0]),
                                   size=11, color=HINT, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)],
                          spacing=0, expand=True),
                ft.IconButton(icon=ft.Icons.ARROW_UPWARD, icon_size=16, tooltip="Move up",
                              disabled=i == 0, on_click=lambda e, i=i: self._move(i, -1)),
                ft.IconButton(icon=ft.Icons.ARROW_DOWNWARD, icon_size=16, tooltip="Move down",
                              disabled=i == len(self.forms) - 1, on_click=lambda e, i=i: self._move(i, 1)),
                ft.IconButton(icon=ft.Icons.CONTENT_COPY, icon_size=16, tooltip="Copy",
                              on_click=lambda e, i=i: self._copy(i)),
                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_size=16, icon_color=ft.Colors.RED_400,
                              tooltip="Delete", on_click=lambda e, i=i: self._delete(i)),
            ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding(6, 4, 6, 4), on_click=lambda e, i=i: self._open(i),
                bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.PRIMARY) if sel else None,
                border=ft.Border(bottom=ft.BorderSide(1, DIVIDER))))
        self.list.controls = rows

    def _apply(self) -> None:
        """Push the alert list into the engine, save, refresh."""
        self.ctl.set_triggers(A.with_user_alerts(list(self.ctl.triggers), self.forms))
        self.rebuild()
        self.on_changed()

    # ------------------------------------------------------------ editor

    def _draw_swatches(self) -> None:
        def sw(name, hexc):
            on = hexc.upper() == (self.color or "").upper()
            return ft.Container(width=26, height=26, bgcolor=hexc, border_radius=13, tooltip=name,
                                border=ft.Border.all(3, ft.Colors.WHITE if on else ft.Colors.TRANSPARENT),
                                on_click=lambda e, c=hexc: self._pick_color(c))
        self.swatches.controls = [sw(n, c) for n, c in A.PALETTE.items()]

    def _pick_color(self, c: str) -> None:
        self.color = c
        self._draw_swatches()

    def _draw_entities(self) -> None:
        n = len(self.entities)
        self.entity_count.value = f"{n} selected" if n else ""
        self.entity_chips.controls = [
            ft.Container(ft.Row([ft.Text(self.entity_label.get(c, str(c)), size=12),
                                 ft.IconButton(icon=ft.Icons.CLOSE, icon_size=14, tooltip="Remove",
                                               on_click=lambda e, c=c: self._remove_entity(c))],
                                spacing=0, tight=True),
                         padding=ft.Padding(10, 0, 0, 0), border_radius=14,
                         bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.ON_SURFACE))
            for c in self.entities]

    def _entity_search(self, e=None) -> None:
        """Show the matches, each with a tick box; ticking adds or removes it
        and leaves the list open so several can be picked."""
        found = ES.search(self.entity_items, self.f_entity.value or "", limit=10, lookup=self.call_lookup)
        q = (self.f_entity.value or "").strip()
        if not q:
            self.entity_box.visible = False
            return
        if not found:
            self.entity_results.controls = [ft.Container(ft.Text("No entity matches", color=ft.Colors.OUTLINE,
                                                                 size=12), padding=10)]
        else:
            self.entity_results.controls = [
                ft.Checkbox(label=it.label, value=it.code in self.entities,
                            on_change=lambda ev, c=it.code: self._tick_entity(c, ev.control.value))
                for it in found]
        self.entity_box.visible = True

    async def _entity_first(self, e) -> None:
        """Enter adds the top match and clears the box, ready for the next one."""
        found = ES.search(self.entity_items, self.f_entity.value or "", limit=1, lookup=self.call_lookup)
        if found and found[0].code not in self.entities:
            self.entities.append(found[0].code)
            self._draw_entities()
        self.f_entity.value = ""
        self.entity_box.visible = False
        self.control.update()
        await self.f_entity.focus()

    def _tick_entity(self, code: int, on) -> None:
        if on and code not in self.entities:
            self.entities.append(code)
        elif not on:
            self.entities = [c for c in self.entities if c != code]
        self._draw_entities()

    def _remove_entity(self, code: int) -> None:
        self.entities = [c for c in self.entities if c != code]
        self._draw_entities()
        if self.entity_box.visible:
            self._entity_search()  # untick it in the open list too

    def _load(self, f: A.AlertForm) -> None:
        self.editing = f
        self.f_name.value, self.f_enabled.value = f.name, f.enabled
        self.f_calls.value = ", ".join(f.calls)
        self.f_not_calls.value = ", ".join(f.not_calls)
        self.f_not_prefixes.value = ", ".join(f.not_prefixes)
        self.entities = list(f.entities)
        self._draw_entities()
        self.f_entity.value, self.entity_box.visible = "", False
        self.g_dx_cont.set(f.dx_cont)
        self.g_bands.set(f.bands)
        self.g_modes.set(f.modes)
        self.g_needs.set(f.needs)
        self.g_sp_cont.set(f.spotter_cont)
        self.f_time_from.value, self.f_time_to.value = f.time_from, f.time_to
        self.f_cq.value = A.format_zones(f.cq_zones)
        self.f_grid.value = ", ".join(f.grids)
        self.f_states.value = ", ".join(f.states)
        self._source = f.source
        self.f_words.value = ", ".join(f.comment_words)
        self.color = f.color
        self._draw_swatches()
        self.f_bold.value, self.f_show.value = f.bold, f.show_always
        self.f_voice.value, self.f_voice_text.value = f.voice, f.voice_text
        self.f_history.value = f.history
        self.f_notify.value = f.notify
        self.f_repeat.value = f"{f.repeat_min:g}"
        self.err.value = ""
        self.right.content = self.editor_body

    def _read(self) -> A.AlertForm | str:
        try:
            repeat = float((self.f_repeat.value or "0").strip())
        except ValueError:
            return "Repeat minutes must be a number"
        zones = A.parse_zones(self.f_cq.value or "")
        if isinstance(zones, str):
            return zones
        return A.AlertForm(
            id=self.editing.id if self.editing else "",
            name=(self.f_name.value or "").strip(), enabled=bool(self.f_enabled.value),
            calls=A.split_words(self.f_calls.value), entities=list(self.entities),
            not_calls=A.split_words(self.f_not_calls.value), not_prefixes=A.split_words(self.f_not_prefixes.value),
            dx_cont=self.g_dx_cont.get(), spotter_cont=self.g_sp_cont.get(), bands=self.g_bands.get(),
            modes=self.g_modes.get(), needs=self.g_needs.get(), source=self._source or "any",
            time_from=(self.f_time_from.value or "").strip(), time_to=(self.f_time_to.value or "").strip(),
            cq_zones=zones, grids=A.split_words(self.f_grid.value),
            states=A.split_words(self.f_states.value),
            comment_words=A.split_words(self.f_words.value), color=self.color,
            bold=bool(self.f_bold.value), show_always=bool(self.f_show.value),
            voice=bool(self.f_voice.value), voice_text=self.f_voice_text.value or "",
            history=bool(self.f_history.value), notify=bool(self.f_notify.value), repeat_min=repeat)

    # ------------------------------------------------------------ events

    def _open(self, i: int) -> None:
        self.selected = i
        self._load(copy.deepcopy(self.forms[i]))
        self.rebuild()

    def _new(self, e) -> None:
        used = {f.color for f in self.forms}
        color = next((c for c in A.PALETTE.values() if c not in used), A.PALETTE["Green"])
        self.selected = None
        self._load(A.AlertForm(name=f"Alert {len(self.forms) + 1}", color=color))
        self.rebuild()

    def _save(self, e) -> None:
        f = self._read()
        if isinstance(f, str):
            self.err.value = f
            return
        problems = A.validate(f)
        if problems:
            self.err.value = "  •  ".join(problems)
            return
        self.err.value = ""
        if self.selected is None:
            self.forms.append(f)
            self.selected = len(self.forms) - 1
        else:
            self.forms[self.selected] = f
        self._apply()
        self.editing = self.forms[self.selected]  # now has its id

    def _cancel(self, e) -> None:
        self.selected, self.editing = None, None
        self.right.content = self.placeholder
        self.rebuild()

    def _toggle(self, i: int, e) -> None:
        self.forms[i].enabled = bool(e.control.value)
        if self.selected == i:
            self.f_enabled.value = self.forms[i].enabled
        self._apply()

    def _move(self, i: int, step: int) -> None:
        j = i + step
        if 0 <= j < len(self.forms):
            self.forms[i], self.forms[j] = self.forms[j], self.forms[i]
            if self.selected in (i, j):
                self.selected = j if self.selected == i else i
            self._apply()

    def _copy(self, i: int) -> None:
        f = copy.deepcopy(self.forms[i])
        f.id, f.name = "", f"{f.name} (copy)"
        self.forms.insert(i + 1, f)
        self.selected = i + 1
        self._apply()
        self._load(copy.deepcopy(self.forms[i + 1]))

    def _delete(self, i: int) -> None:
        del self.forms[i]
        if self.selected == i:
            self._cancel(None)
        elif self.selected is not None and self.selected > i:
            self.selected -= 1
        self._apply()

    def _hear(self, e) -> None:
        if self.speaker is None or not self.speaker.available:
            self.err.value = "No voice found on this computer"
            return
        from types import SimpleNamespace

        from services import speech

        demo = SimpleNamespace(dx_call="VP8PJ", band="20m", mode="CW", freq_khz=14025.0)
        self.speaker.say(speech.alert_text(self.f_voice_text.value or "{call} on {band}", demo))
