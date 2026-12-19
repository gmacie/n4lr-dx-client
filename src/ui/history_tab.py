"""History tab: the spot history files (app.history), to look at and delete.

Left: Watch / Alarms, then the files (one per call), newest spot first.
Right: the chosen file's spots, newest first (click a heading to sort), with Delete and Open folder.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

from app.history import History, sort_rows

CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
DIVIDER = ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
HINT = ft.Colors.ON_SURFACE_VARIANT
SHOW_MAX = 2000  # spots drawn at once; the file keeps them all
COLS = [("utc", "UTC", 130), ("freq_khz", "Freq", 80), ("band", "Band", 56), ("mode", "Mode", 56),
        ("spotter", "Spotter", 110), ("comment", "Comment", 260), ("entity", "Entity", 160), ("alarm", "Alarm", 160)]
LABELS = {"watch": "Watch list", "alarm": "Alarms"}


class HistoryTab:
    def __init__(self, page: ft.Page, history: History, show_in_folder: Callable):
        self.page, self.history, self.show_in_folder = page, history, show_in_folder
        self.folder = "watch"
        self.chosen: str | None = None  # file name in self.folder
        self.sort_key, self.sort_desc = "utc", True  # newest first; click a heading to sort by it

        self.folder_btns = {f: ft.TextButton(content=ft.Text(LABELS[f]), on_click=lambda e, f=f: self._pick_folder(f))
                            for f in LABELS}
        self.files = ft.ListView(spacing=0, expand=True)
        self.title = ft.Text("", size=18, weight=ft.FontWeight.BOLD)
        self.note = ft.Text("", size=12, color=HINT)
        self.del_btn = ft.TextButton(content=ft.Text("Delete this file"), icon=ft.Icons.DELETE_OUTLINE,
                                     icon_color=ft.Colors.RED_400, on_click=self._ask_delete, disabled=True)
        self.spots_box = ft.Container(expand=True)

        self.head = ft.Container(padding=ft.Padding(10, 6, 10, 6),
                                 bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.ON_SURFACE))
        self._draw_head()
        left = ft.Container(ft.Column([
            ft.Row([ft.Text("Spot history", size=18, weight=ft.FontWeight.BOLD),
                    ft.IconButton(icon=ft.Icons.REFRESH, tooltip="Refresh", on_click=lambda e: self.refresh())],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Text("Tick History on a Watch list call, or \"Save its spots to history\" on an alarm, "
                    "and every spot is saved here, one file per call.", size=12, color=HINT),
            ft.Row(list(self.folder_btns.values()), spacing=4),
            ft.Container(self.files, expand=True, border=ft.Border.all(1, DIVIDER), border_radius=6),
            ft.TextButton(content=ft.Text("Open folder"), icon=ft.Icons.FOLDER_OPEN, on_click=self._open_folder),
        ], spacing=8, expand=True), width=320, bgcolor=CARD, border_radius=10, padding=14)
        right = ft.Container(ft.Column([
            ft.Row([ft.Column([self.title, self.note], spacing=2, tight=True), self.del_btn],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Container(ft.Column([ft.Row([self.head], scroll=ft.ScrollMode.AUTO), self.spots_box], spacing=0, expand=True),
                         expand=True, border=ft.Border.all(1, DIVIDER), border_radius=6),
        ], spacing=8, expand=True), expand=True, bgcolor=CARD, border_radius=10, padding=14)
        self.control = ft.Row([left, right], spacing=12, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)
        self.refresh()

    # ------------------------------------------------------------ drawing

    def refresh(self) -> None:
        for f, b in self.folder_btns.items():
            b.style = ft.ButtonStyle(bgcolor=ft.Colors.with_opacity(0.16, ft.Colors.PRIMARY) if f == self.folder else None)
        infos = self.history.files(self.folder)
        if self.chosen not in {i.name for i in infos}:
            self.chosen = infos[0].name if infos else None
        if not infos:
            self.files.controls = [ft.Container(ft.Text("No history files yet", color=ft.Colors.OUTLINE),
                                                padding=ft.Padding(10, 8, 10, 8))]
        else:
            self.files.controls = [self._file_row(i) for i in infos]
        self._draw_spots()

    def _file_row(self, info) -> ft.Control:
        on = info.name == self.chosen
        return ft.Container(
            ft.Row([ft.Text(info.call, weight=ft.FontWeight.BOLD, width=110),
                    ft.Column([ft.Text(f"{info.spots:,} spot{'s' if info.spots != 1 else ''}", size=12),
                               ft.Text(f"last {info.last} UTC" if info.last else "", size=11, color=HINT)],
                              spacing=0, tight=True)], spacing=8),
            padding=ft.Padding(10, 6, 10, 6), ink=True, on_click=lambda e, n=info.name: self._pick_file(n),
            bgcolor=ft.Colors.with_opacity(0.16, ft.Colors.PRIMARY) if on else None,
            border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))

    def _draw_head(self) -> None:
        """Column headings: click to sort, click again to turn the order round."""
        cells = []
        for k, label, w in COLS:
            on = k == self.sort_key
            arrow = (ft.Icon(ft.Icons.ARROW_DOWNWARD if self.sort_desc else ft.Icons.ARROW_UPWARD, size=13,
                             color=ft.Colors.PRIMARY) if on else None)
            cells.append(ft.Container(
                ft.Row([ft.Text(label, weight=ft.FontWeight.BOLD, size=12,
                                color=ft.Colors.PRIMARY if on else None)] + ([arrow] if arrow else []),
                       spacing=3, tight=True),
                width=w, ink=True, on_click=lambda e, k=k: self._sort_by(k),
                tooltip=f"Sort by {label.lower()}"))
        self.head.content = ft.Row(cells, spacing=0)

    def _sort_by(self, key: str) -> None:
        if key == self.sort_key:
            self.sort_desc = not self.sort_desc
        else:  # dates newest first; bands, modes and the rest from the top (160m, A...)
            self.sort_key, self.sort_desc = key, key == "utc"
        self._draw_head()
        self._draw_spots()
        self.page.update()

    def _draw_spots(self) -> None:
        if self.chosen is None:
            self.title.value, self.note.value, self.del_btn.disabled = LABELS[self.folder], "", True
            self.spots_box.content = ft.Container(ft.Text("Pick a call on the left", color=ft.Colors.OUTLINE), padding=12)
            return
        rows = sort_rows(self.history.read(self.folder, self.chosen), self.sort_key, self.sort_desc)
        call = rows[0]["call"] if rows else self.chosen.removesuffix(".csv").replace("_", "/")
        self.title.value = call
        shown = f" (first {SHOW_MAX:,} shown)" if len(rows) > SHOW_MAX else ""
        self.note.value = (f"{len(rows):,} spot{'s' if len(rows) != 1 else ''}{shown} · {LABELS[self.folder]} · "
                           f"{self.history.path(self.folder, self.chosen)}")
        self.del_btn.disabled = False
        # a fresh list each time (scrolling an old one back to the top isn't reliable here)
        lines = ft.ListView(spacing=0, expand=True, controls=[
            ft.Container(ft.Row([ft.Text(r.get(k, ""), width=w, size=13, no_wrap=True,
                                         overflow=ft.TextOverflow.ELLIPSIS, tooltip=r.get(k) if k == "comment" else None)
                                 for k, _, w in COLS], spacing=0),
                         padding=ft.Padding(10, 3, 10, 3), border=ft.Border(bottom=ft.BorderSide(1, DIVIDER)))
            for r in rows[:SHOW_MAX]])
        self.spots_box.content = ft.Row([ft.Container(lines, width=sum(w for _, _, w in COLS) + 20)],
                                        scroll=ft.ScrollMode.AUTO, expand=True,
                                        vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    # ------------------------------------------------------------ events

    def _pick_folder(self, folder: str) -> None:
        self.folder, self.chosen = folder, None
        self.refresh()
        self.page.update()

    def _pick_file(self, name: str) -> None:
        self.chosen = name
        self.refresh()
        self.page.update()

    def _open_folder(self, e) -> None:
        d = self.history.root / self.folder
        d.mkdir(parents=True, exist_ok=True)
        target = self.history.path(self.folder, self.chosen) if self.chosen else d / "x"
        self.show_in_folder(target)

    def _ask_delete(self, e) -> None:
        if self.chosen is None:
            return
        name, folder = self.chosen, self.folder

        def really(_):
            self.page.pop_dialog()
            self.history.delete(folder, name)
            self.chosen = None
            self.refresh()
            self.page.update()

        call = name.removesuffix(".csv").replace("_", "/")
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Delete the {call} history?"),
            content=ft.Text(f"All saved spots of {call} in {LABELS[folder]} are deleted. "
                            "New spots start a new file, as long as History is still ticked."),
            actions=[ft.TextButton(content=ft.Text("Cancel"), on_click=lambda _: self.page.pop_dialog()),
                     ft.Button(content=ft.Text("Delete"), icon=ft.Icons.DELETE, on_click=really)]))
