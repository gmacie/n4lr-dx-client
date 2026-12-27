"""Cluster command help (the ? next to Send on Live Spots).

Common CC Cluster commands, grouped. Clicking one puts it in the Command
box to edit or send. Parts in <angle brackets> are to be filled in.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

HELP: list[tuple[str, list[tuple[str, str]]]] = [
    ("Show spots", [
        ("SH/DX", "Recent spots, all of them (ignores your filters)"),
        ("SH/DX/100", "Last 100 spots"),
        ("SH/DX <call>", "Recent spots of one call, e.g. SH/DX 3Y0J"),
        ("SH/MYDX", "Recent spots that pass your cluster filters"),
        ("SH/MYDX/50", "Last 50 spots that pass your filters"),
    ]),
    ("Skimmer (RBN) spots", [
        ("SET/SKIMMER", "Turn skimmer spots on (CW, RTTY, PSK)"),
        ("SET/NOSKIMMER", "Turn all skimmer spots off"),
        ("SET/FT8", "Skimmer FT8 spots on"),
        ("SET/NOFT8", "Skimmer FT8 spots off"),
        ("SET/FT4", "Skimmer FT4 spots on"),
        ("SET/NOFT4", "Skimmer FT4 spots off"),
        ("SET/NOCW", "Skimmer CW spots off"),
        ("SET/NORTTY", "Skimmer RTTY spots off"),
    ]),
    ("Cluster filters (kept by the node between logins)", [
        ("SH/FILTER", "Show all your band, mode, country and state spot filters"),
        ("SET/FILTER DOC/PASS K,VE", "Only spots made by spotters in the US and Canada"),
        ("SET/FILTER DXCTY/REJECT K", "No spots of US stations"),
        ("SET/FILTER DXCTY/PASS <prefix>", "Only spots of these countries"),
        ("SET/FILTER DXBM/PASS <band>", "Only these bands, in meters, e.g. 160,80,40"),
        ("SET/NOFILTER", "Remove all your filters"),
    ]),
    ("Other", [
        ("SH/SETTINGS", "Show your profile (name, QTH, grid, home node) and display options"),
        ("SH/WWV/5", "Last 5 WWV propagation reports (also on the WWV tab)"),
        ("SH/WCY/5", "Last 5 WCY reports from DK0WCY (WWV tab, WCY)"),
        ("DX <freq> <call> <comment>", "Send a spot, e.g. DX 14025 VP8PJ TNX QSO"),
        ("HELP", "The node's own list of commands"),
    ]),
]


def show(page: ft.Page, put: Callable[[str], None], software: str = "") -> None:
    """Open the help. Clicking a command calls put(command) and closes it.
    On DXSpider or AR-Cluster: a note with that software's own commands."""
    def pick(cmd: str):
        page.pop_dialog()
        put(cmd)

    from app.node_types import other  # noqa: PLC0415

    from .node_note import note_card  # noqa: PLC0415

    t = other(software)
    if t is not None:
        page.show_dialog(ft.AlertDialog(
            title=ft.Text("Cluster commands"),
            content=ft.Container(ft.Column([note_card(t, "The commands listed here", pick)], tight=True,
                                           scroll=ft.ScrollMode.AUTO), width=940),
            actions=[ft.TextButton(content=ft.Text("Close"), on_click=lambda e: page.pop_dialog())]))
        return

    rows: list[ft.Control] = []
    for title, cmds in HELP:
        rows.append(ft.Text(title, size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.PRIMARY))
        for cmd, what in cmds:
            rows.append(ft.Container(
                ft.Row([ft.Container(ft.Text(cmd, font_family="Consolas", weight=ft.FontWeight.BOLD), width=300),
                        ft.Text(what, size=13, color=ft.Colors.ON_SURFACE_VARIANT, expand=True)], spacing=10),
                padding=ft.Padding(8, 5, 8, 5), border_radius=4, ink=True,
                tooltip="Put in the Command box", on_click=lambda e, c=cmd: pick(c)))
        rows.append(ft.Container(height=6))
    rows.append(ft.Text("Click a command to put it in the Command box, then edit it and press Enter or Send. "
                        "Your filters on the cluster node work alongside this app's own filters and alerts.",
                        size=12, color=ft.Colors.ON_SURFACE_VARIANT))
    page.show_dialog(ft.AlertDialog(
        title=ft.Text("Cluster commands"),
        content=ft.Container(ft.Column(rows, spacing=0, scroll=ft.ScrollMode.AUTO, tight=True), width=760, height=560),
        actions=[ft.TextButton(content=ft.Text("Close"), on_click=lambda e: page.pop_dialog())],
    ))
