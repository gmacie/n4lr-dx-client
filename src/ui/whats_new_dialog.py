"""The What's new dialog: after an upgrade, and from Help > What's new."""

from __future__ import annotations

import flet as ft

WEBSITE = "https://www.lrspots.com"
HINT = ft.Colors.ON_SURFACE_VARIANT


def whats_new_dialog(page: ft.Page, version: str, entries: list[tuple[str, str]],
                     faq_url: str = "") -> ft.AlertDialog:
    """entries: [(version, markdown)], newest first."""
    body = []
    for i, (v, md) in enumerate(entries):
        if len(entries) > 1:
            body.append(ft.Text(f"Version {v}", size=15, weight=ft.FontWeight.BOLD,
                                color=None if i == 0 else HINT))
        body.append(ft.Markdown(md, selectable=True, auto_follow_links=True,
                                extension_set=ft.MarkdownExtensionSet.GITHUB_FLAVORED))
    if not body:
        body.append(ft.Text("Nothing new written down for this version."))

    links = [ft.TextButton(content=ft.Text("www.lrspots.com"), icon=ft.Icons.LANGUAGE, url=WEBSITE, tooltip=WEBSITE)]
    if faq_url:
        links.append(ft.TextButton(content=ft.Text("FAQ"), icon=ft.Icons.HELP_OUTLINE, url=faq_url, tooltip=faq_url))

    return ft.AlertDialog(
        modal=False,
        title=ft.Row([ft.Image(src="icon.png", width=48, height=48),
                      ft.Column([ft.Text("What's new in LRspots", size=20, weight=ft.FontWeight.BOLD),
                                 ft.Text(f"Version {version}", size=13, color=HINT)], spacing=0, tight=True)],
                     spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        content=ft.Container(ft.Column(body, spacing=8, scroll=ft.ScrollMode.AUTO, tight=True),
                             width=580, height=360),
        actions=[
            ft.Row([*links,
                    ft.Text("Enjoying it? Tell a friend about www.lrspots.com. 73!", size=12, color=HINT,
                            expand=True, text_align=ft.TextAlign.RIGHT)],
                   spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Button(content=ft.Text("Let's go"), icon=ft.Icons.CHECK, on_click=lambda e: page.pop_dialog()),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
