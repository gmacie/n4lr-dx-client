"""N4LR DX Client - entry point.

For now this is a placeholder window so the build/release pipeline can be
tested end to end before the real UI is written. It does load the engine
and the DXCC list, so a tester build proves the packaging works.
"""

import flet as ft

from engine import default_list

APP_VERSION = "0.1.0"


def main(page: ft.Page):
    page.title = f"N4LR DX Client {APP_VERSION}"
    page.window.width = 900
    page.window.height = 600

    dxcc = default_list()
    page.add(
        ft.Text(f"N4LR DX Client {APP_VERSION}", size=24, weight=ft.FontWeight.BOLD),
        ft.Text("Filter engine loaded."),
        ft.Text(f"DXCC list: {len(dxcc.current())} current entities, {len(dxcc.deleted())} deleted."),
        ft.Text("The spot table and trigger editor come next."),
    )


if __name__ == "__main__":
    ft.run(main)
