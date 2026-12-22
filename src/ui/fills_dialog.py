"""New confirmations: what each LoTW sync newly confirmed, newest first."""

from __future__ import annotations

from typing import Callable

import flet as ft

from engine.fills import Fill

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


def fills_dialog(page: ft.Page, fills: list[Fill], open_folder: Callable[[], None]) -> ft.AlertDialog:
    head = ft.Row([ft.Container(ft.Text(n, weight=ft.FontWeight.BOLD, size=13), width=w) for n, w in COLS],
                  spacing=6)
    if fills:
        body = ft.ListView([_row(f) for f in fills[:SHOW_MAX]], spacing=6, height=380)
        last = fills[0].synced
        fresh = sum(1 for f in fills if f.synced == last)
        intro = (f"Your last sync with something new ({last}) found {fresh}. "
                 "Each line is one QSO and what it filled, newest first.")
    else:
        body = ft.Container(ft.Text("Nothing yet. After your next LoTW sync, any new DXCC entity, Challenge slot, "
                                    "mode slot or VUCC/FFMA grid shows here, with the call and date."),
                            height=80)
        intro = ""
    return ft.AlertDialog(
        title=ft.Text("New confirmations from LoTW"),
        content=ft.Column([ft.Text(intro, size=13, color=HINT), head, ft.Divider(height=1), body],
                          tight=True, spacing=8, width=sum(w for _, w in COLS) + 6 * len(COLS)),
        actions=[ft.TextButton(content=ft.Text("Open LoTW files folder"), icon=ft.Icons.FOLDER_OPEN,
                               on_click=lambda e: open_folder()),
                 ft.Button(content=ft.Text("Close"), on_click=lambda e: page.pop_dialog())],
        actions_alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
    )
