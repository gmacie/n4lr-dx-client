"""The note shown on LRspots's CC Cluster pages when the server runs something
else (DXSpider, AR-Cluster): use that software's commands, with its manual
and a few examples. Clicking an example puts it in the Command box."""

from __future__ import annotations

from typing import Callable

import flet as ft

from app.node_types import COMMON, NodeType, note, with_call

HINT = ft.Colors.ON_SURFACE_VARIANT
callsign: Callable[[], str] = lambda: ""  # the login call with SSID (Settings), set by the app


def _examples(t: NodeType, put: Callable[[str], None] | None) -> list[ft.Control]:
    """The example commands, each a click away from the Command box."""
    examples = []
    for cmd, does in t.examples + COMMON:
        cmd = with_call(cmd, callsign())
        text = ft.Row([ft.Container(ft.Text(cmd, font_family="Consolas", weight=ft.FontWeight.BOLD, size=13,
                                            selectable=put is None), width=470),
                       ft.Text(does, size=12, color=HINT, expand=True)], spacing=10)
        examples.append(ft.Container(text, padding=ft.Padding(8, 4, 8, 4), border_radius=4,
                                     ink=put is not None, tooltip="Put in the Command box" if put else None,
                                     on_click=(lambda e, c=cmd: put(c)) if put else None))
    return examples


def note_card(t: NodeType, what: str = "These settings",
              put: Callable[[str], None] | None = None) -> ft.Control:
    """A card: the note, the manual links, and example commands."""
    examples = _examples(t, put)
    return ft.Container(ft.Column([
        ft.Row([ft.Icon(ft.Icons.INFO_OUTLINE, color=ft.Colors.TERTIARY),
                ft.Text(f"{t.name} server", size=16, weight=ft.FontWeight.BOLD)], spacing=8),
        ft.Text(note(t.key, what), size=13),
        ft.Row([ft.TextButton(content=ft.Text(text), icon=ft.Icons.OPEN_IN_NEW, url=url, tooltip=url)
                for text, url in t.links], spacing=4, wrap=True),
        ft.Text("A few commands to start with:", size=13, weight=ft.FontWeight.BOLD),
        ft.Column(examples, spacing=0),
    ], spacing=8, tight=True), bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.ON_SURFACE), border_radius=10,
        padding=16, width=900)


def compact_note(t: NodeType, put: Callable[[str], None] | None = None,
                 lead: list[ft.Control] | None = None) -> ft.Control:
    """One line for Cluster Log: which software, its manual, and its example
    commands behind a button (they open in a small panel below)."""
    examples = ft.Container(visible=False)

    def toggle(e) -> None:
        if examples.content is None:  # built the first time it's opened
            examples.content = ft.Container(
                ft.Column(_examples(t, put), spacing=0, tight=True), width=900, padding=ft.Padding(8, 6, 8, 6),
                bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.ON_SURFACE), border_radius=10)
        examples.visible = not examples.visible
        btn.content = ft.Text("Hide commands" if examples.visible else "Commands to try")
        btn.icon = ft.Icons.EXPAND_LESS if examples.visible else ft.Icons.EXPAND_MORE
        e.page.update()

    btn = ft.TextButton(content=ft.Text("Commands to try"), icon=ft.Icons.EXPAND_MORE, on_click=toggle,
                        tooltip=f"Example {t.name} commands; click one to put it in the Command box")
    line = ft.Row([
        *(lead or []),  # Cluster Log's own buttons (Show my station), first on the line
        ft.Icon(ft.Icons.INFO_OUTLINE, color=ft.Colors.TERTIARY, size=18),
        ft.Text(f"{t.name} server: type its own commands in the Command box below.", size=13),
        *[ft.TextButton(content=ft.Text(text), icon=ft.Icons.OPEN_IN_NEW, url=url, tooltip=url)
          for text, url in t.links],
        btn,
    ], spacing=6, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
    return ft.Column([line, examples], spacing=4, tight=True)
