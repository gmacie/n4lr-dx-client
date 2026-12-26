"""New confirmations: what each LoTW sync newly confirmed, newest first."""

from __future__ import annotations

from typing import Callable

import flet as ft

from engine.fills import AWARD_NAMES, Fill, for_award

HINT = ft.Colors.ON_SURFACE_VARIANT
COLS = (("Synced", 150), ("Call", 100), ("Entity", 190), ("Band", 60), ("Mode", 60), ("Worked", 96), ("New", 260))
SHOW_MAX = 300


def _row(f: Fill) -> ft.Row:
    vals = (f.synced.replace(" UTC", "Z"), f.call or "?", f.entity, f.band, f.mode, f.qso_date, ", ".join(f.filled))
    cells = []
    for (name, w), v in zip(COLS, vals):
        t = ft.Text(v, size=13, no_wrap=name != "New", overflow=ft.TextOverflow.ELLIPSIS,
                    weight=ft.FontWeight.BOLD if name == "Call" else None, selectable=True,
                    color=ft.Colors.PRIMARY if name == "New" and "New DXCC" in v else None)
        cells.append(ft.Container(t, width=w, tooltip=v if len(v) > 18 else None))
    return ft.Row(cells, spacing=6, vertical_alignment=ft.CrossAxisAlignment.START)


def fills_dialog(page: ft.Page, fills: list[Fill], open_folder: Callable[[], None],
                 award: str | None = None, band: str = "6m") -> ft.AlertDialog:
    """fills: every new confirmation, newest first. award: show only those for
    one award (a tab's button: "challenge", "dxcc", "vucc", "ffma"), with a
    Show all button; None: all of them."""
    name = AWARD_NAMES.get(award or "", "")
    shown = [f for f in fills if for_award(f, award, band)]
    head = ft.Row([ft.Container(ft.Text(n, weight=ft.FontWeight.BOLD, size=13), width=w) for n, w in COLS],
                  spacing=6)
    if shown:
        body = ft.ListView([_row(f) for f in shown[:SHOW_MAX]], spacing=6, height=380)
        last = shown[0].synced
        fresh = sum(1 for f in shown if f.synced == last)
        intro = (f"Your last sync with something new{' for ' + name if name else ''} ({last}) found {fresh}. "
                 "Each line is one QSO and what it filled, newest first.")
    else:
        what = {"challenge": "Challenge slot", "dxcc": "DXCC entity or mode",
                "vucc": f"VUCC grid on {band}", "ffma": "FFMA grid"}.get(award or "",
                                                                       "DXCC entity, Challenge slot, mode slot or "
                                                                       "VUCC/FFMA grid")
        more = f" ({len(fills)} for other awards: Show all.)" if fills and award else ""
        body = ft.Container(ft.Text(f"Nothing yet. After a LoTW sync, any new {what} shows here, with the call "
                                    f"and date.{more}"), height=80)
        intro = ""

    def show_all(e) -> None:
        page.pop_dialog()
        page.show_dialog(fills_dialog(page, fills, open_folder))

    left = [ft.TextButton(content=ft.Text("Open LoTW files folder"), icon=ft.Icons.FOLDER_OPEN,
                          on_click=lambda e: open_folder())]
    if award:
        left.insert(0, ft.TextButton(content=ft.Text("Show all"), icon=ft.Icons.LIST, on_click=show_all,
                                     tooltip="Every new confirmation, for every award"))
    return ft.AlertDialog(
        title=ft.Text(f"New {name} confirmations from LoTW" if name else "New confirmations from LoTW"),
        content=ft.Column([ft.Text(intro, size=13, color=HINT), head, ft.Divider(height=1), body],
                          tight=True, spacing=8, width=sum(w for _, w in COLS) + 6 * len(COLS)),
        actions=[ft.Row(left, spacing=4, tight=True),
                 ft.Button(content=ft.Text("Close"), on_click=lambda e: page.pop_dialog())],
        actions_alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
    )
