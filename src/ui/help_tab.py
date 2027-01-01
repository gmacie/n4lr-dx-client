"""Help tab: About (version, newest release on GitHub) and useful links."""

from __future__ import annotations

import asyncio

import flet as ft

from services import updates
from services.settings import data_dir

CARD = ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
HINT = ft.Colors.ON_SURFACE_VARIANT


CLUB_URL = "https://599dxa.org"


def _link(text: str, url: str, icon=ft.Icons.OPEN_IN_NEW) -> ft.TextButton:
    return ft.TextButton(content=ft.Text(text), icon=icon, url=url, tooltip=url)


class HelpTab:
    def __init__(self, version: str, on_whats_new=None):
        self.version = version
        self.update_text = ft.Text("", size=13)
        self.update_link = ft.Container()
        self.check_btn = ft.TextButton(content=ft.Text("Check for updates"), icon=ft.Icons.REFRESH,
                                       on_click=self._check)
        self._checked = False

        about = ft.Container(ft.Column([
            ft.Text("About", size=18, weight=ft.FontWeight.BOLD),
            ft.Row([ft.Image(src="icon.png", width=110, height=110),
                    ft.Column([ft.Text("LRspots", size=20, weight=ft.FontWeight.BOLD),
                               ft.Text("the N4LR DX Client", size=13, color=HINT),
                               ft.Text(f"Version {version}", size=14)], spacing=2),
                    ft.Container(expand=True),
                    ft.Container(ft.Column([ft.Image(src="599dxa.png", height=80, fit=ft.BoxFit.CONTAIN),
                                            ft.Text("Member of the 599DXA", size=12, color=HINT)],
                                           spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                 url=CLUB_URL, tooltip=CLUB_URL)],
                   spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text("A DX cluster client for DXCC, Challenge and grid chasers, with HamAlert-style alerts.\n"
                    "Open source under the MIT License. © 2026–2027 Gordy, N4LR.", size=13, color=HINT),
            ft.Text("With thanks to Lee Sawkins, VE7CC, author of CC User and CC Cluster, "
                    "whose work inspired LRspots.", size=13, italic=True, color=HINT),
            ft.Row([ft.Text("Data folder:", size=13, color=HINT),
                    ft.Text(str(data_dir()), size=13, font_family="Consolas", selectable=True)], spacing=8),
            ft.Row(([ft.TextButton(content=ft.Text("What's new"), icon=ft.Icons.NEW_RELEASES_OUTLINED,
                                   on_click=on_whats_new)] if on_whats_new else [])
                   + [self.check_btn, self.update_text], spacing=10,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.update_link,
            ft.Row([_link("Website", "https://www.lrspots.com", ft.Icons.LANGUAGE),
                    _link("FAQ", updates.REPO_URL + "/blob/main/docs/FAQ.md", ft.Icons.HELP_OUTLINE),
                    _link("All releases", updates.RELEASES_URL, ft.Icons.NEW_RELEASES),
                    _link("Source code on GitHub", updates.REPO_URL, ft.Icons.CODE),
                    _link("Report a problem", updates.REPO_URL + "/issues", ft.Icons.BUG_REPORT)],
                   spacing=4, wrap=True),
        ], spacing=8), bgcolor=CARD, border_radius=10, padding=16, width=760)

        links = ft.Container(ft.Column([
            ft.Text("Links", size=18, weight=ft.FontWeight.BOLD),
            ft.Row([_link("CC Cluster (VE7CC)", "https://www.cccluster.info"),
                    ft.Text("CC Cluster software, CC User and the user manual", size=13, color=HINT)],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([_link("DX cluster node list", "https://dxcluster.info/telnet/DXCLUSTER.htm"),
                    ft.Text("Where the Settings server list comes from", size=13, color=HINT)],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([_link("CTY.DAT (country files)", "https://www.country-files.com"),
                    ft.Text("Prefix data; update it from Settings", size=13, color=HINT)],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([_link("LoTW", "https://lotw.arrl.org"),
                    ft.Text("Logbook of The World", size=13, color=HINT)],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text("Cluster commands: the ? next to the Command box on Live Spots.", size=13, color=HINT),
        ], spacing=6), bgcolor=CARD, border_radius=10, padding=16, width=760)

        self.control = ft.Column([about, links], spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)

    def check_once(self, page: ft.Page) -> None:
        """Check in the background the first time the tab is opened."""
        if not self._checked:
            self._checked = True
            page.run_task(self._check, None)

    async def _check(self, e=None) -> None:
        self.update_text.value, self.update_text.color = "Checking GitHub...", HINT
        self.update_link.content = None
        self._refresh()
        try:
            rel = await asyncio.to_thread(updates.fetch_newest)
        except Exception as ex:  # offline, GitHub busy, rate limit
            self.update_text.value, self.update_text.color = f"Couldn't reach GitHub ({ex.__class__.__name__})", \
                ft.Colors.TERTIARY
            self._refresh()
            return
        if rel is None:
            self.update_text.value = "No releases found"
        elif updates.is_newer(rel, self.version):
            self.update_text.value, self.update_text.color = f"A newer version is out: {rel.tag} ({rel.published})", \
                ft.Colors.TERTIARY
            self.update_link.content = _link(f"Download {rel.tag}", rel.url, ft.Icons.DOWNLOAD)
        else:
            self.update_text.value, self.update_text.color = f"Up to date (newest is {rel.tag})", \
                ft.Colors.SECONDARY
            self.update_link.content = _link(f"{rel.tag} release notes", rel.url)
        self._refresh()

    def _refresh(self) -> None:
        try:
            self.control.update()
        except Exception:
            pass  # not on screen yet
