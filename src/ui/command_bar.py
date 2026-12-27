"""The cluster command box: text field, last-10 history, ? help and Send.

Used on Live Spots and at the bottom of the Cluster Log. Both bars share
one history: a command sent from either shows in both drop-downs.
"""

from __future__ import annotations

from typing import Callable

import flet as ft

_BARS: list["CommandBar"] = []  # every bar, to keep their histories in step


class CommandBar:
    software = ""  # the server's software (set by the app): the ? help follows it

    def __init__(self, send_command: Callable[[str], None], history: list[str] | None = None,
                 on_command: Callable[[str], list[str]] | None = None, width: int = 400):
        self.send_command = send_command
        self.on_command = on_command  # remembers a sent command, returns the new history
        self.field = ft.TextField(hint_text="Cluster Command", width=width, dense=True, on_submit=self._on_send)
        self.history_btn = ft.PopupMenuButton(icon=ft.Icons.ARROW_DROP_DOWN, tooltip="Last 10 commands")
        self.set_history(history or [])
        self.controls = [
            ft.Row([self.field, self.history_btn], spacing=0, tight=True),
            ft.IconButton(icon=ft.Icons.HELP_OUTLINE, tooltip="Cluster command help", on_click=self._help),
            ft.TextButton(content=ft.Text("Send"), on_click=self._on_send),
        ]
        _BARS.append(self)

    def _on_send(self, e) -> None:
        cmd = (self.field.value or "").strip()
        if not cmd:
            return
        self.send_command(cmd)
        self.field.value = ""
        if self.on_command is not None:
            history = self.on_command(cmd)
            for bar in _BARS:  # the other bar's drop-down too
                bar.set_history(history)

    def set_history(self, history: list[str]) -> None:
        items = [ft.PopupMenuItem(content=ft.Text(c, font_family="Consolas"),
                                  on_click=lambda e, c=c: self._pick(c)) for c in history]
        self.history_btn.items = items or [ft.PopupMenuItem(content=ft.Text("No commands yet"), disabled=True)]

    def _help(self, e) -> None:
        from . import command_help
        command_help.show(e.page, lambda c: e.page.run_task(self._pick_async, c), CommandBar.software)

    def _pick(self, cmd: str):
        self.field.page.run_task(self._pick_async, cmd)

    async def _pick_async(self, cmd: str) -> None:
        """Put a remembered command in the box; Enter or Send sends it."""
        self.field.value = cmd
        self.field.update()
        await self.field.focus()
