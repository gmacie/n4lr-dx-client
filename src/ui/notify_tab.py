"""Settings > Notifications: send alerts to your phone (WhatsApp via CallMeBot, or ntfy)."""

from __future__ import annotations

import asyncio
import secrets
from typing import Callable

import flet as ft

from services import notify as N

HINT = ft.Colors.ON_SURFACE_VARIANT
CALLMEBOT_HELP = "https://www.callmebot.com/blog/free-api-whatsapp-messages/"
NTFY_HELP = "https://ntfy.sh"
TEST = ("LRspots test", "If you can read this, alerts will reach this phone. 73")


def _section(text: str) -> ft.Text:
    return ft.Text(text, size=16, weight=ft.FontWeight.BOLD)


def _link(text: str, url: str) -> ft.TextButton:
    return ft.TextButton(content=ft.Text(text), icon=ft.Icons.OPEN_IN_NEW, url=url, tooltip=url)


class NotifyTab:
    def __init__(self, page: ft.Page, get: Callable[[], N.NotifySettings], save: Callable[[N.NotifySettings], None],
                 callsign: str = ""):
        self.page, self.get, self.save = page, get, save
        self.callsign = callsign
        c = get()
        self.wa_on = ft.Switch(label="Send to WhatsApp", value=c.whatsapp_on)
        self.wa_phone = ft.TextField(label="Your WhatsApp number", value=c.whatsapp_phone, width=240, dense=True,
                                     hint_text="+15551234567")
        self.wa_key = ft.TextField(label="CallMeBot API key", value=c.whatsapp_key, width=200, dense=True,
                                   password=True, can_reveal_password=True)
        self.wa_note = ft.Text("", size=12)
        self.nt_on = ft.Switch(label="Send to ntfy", value=c.ntfy_on)
        self.nt_topic = ft.TextField(label="Topic", value=c.ntfy_topic, width=280, dense=True,
                                     hint_text="something hard to guess")
        self.nt_server = ft.TextField(label="Server", value=c.ntfy_server or N.NTFY_SERVER, width=240, dense=True)
        self.nt_note = ft.Text("", size=12)
        self.repeat = ft.TextField(label="Repeat after (minutes)", value=f"{c.repeat_min:g}", width=180, dense=True,
                                   keyboard_type=ft.KeyboardType.NUMBER)
        self.boxes = {k: ft.Checkbox(label=N.BUILTIN_NAMES[k], value=k in c.builtins) for k in N.BUILTINS}
        self.note = ft.Text("", size=12)

        self.control = ft.Column([
            ft.Text("Send alerts to your phone, so you hear about a new one when you're away from the radio. "
                    "LRspots has to be running and connected to the cluster.", size=13, color=HINT),
            _section("ntfy"),
            ft.Text("The easy one: free, no account, Android and iPhone. Install the ntfy app on your phone, tap + and subscribe to the same topic "
                    "as here. Anyone who knows the topic can read it, so use one that's hard to guess "
                    "(Make one up gives you one).", size=12, color=HINT),
            ft.Row([self.nt_on, _link("ntfy.sh", NTFY_HELP)], spacing=16,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.nt_topic, ft.TextButton(content=ft.Text("Make one up"), icon=ft.Icons.CASINO,
                                                 on_click=self._make_topic),
                    self.nt_server,
                    ft.OutlinedButton(content=ft.Text("Send test"), icon=ft.Icons.SEND,
                                      on_click=lambda e: self.page.run_task(self._test, "ntfy"))],
                   spacing=12, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.nt_note,
            _section("WhatsApp"),
            ft.Text("Free for personal use through CallMeBot (not part of WhatsApp). On your phone: add CallMeBot "
                    "as a contact and send it the message \"I allow callmebot to send me messages\". It replies "
                    "with your API key. If no key comes within a few minutes, try again the next day. "
                    "CallMeBot is sometimes full and not taking new numbers (its page says so): use ntfy "
                    "meanwhile and try again in a few days.",
                    size=12, color=HINT),
            ft.Row([self.wa_on, _link("CallMeBot's instructions (with its number)", CALLMEBOT_HELP)],
                   spacing=16, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.wa_phone, self.wa_key,
                    ft.OutlinedButton(content=ft.Text("Send test"), icon=ft.Icons.SEND,
                                      on_click=lambda e: self.page.run_task(self._test, "whatsapp"))],
                   spacing=12, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.wa_note,
            _section("What to send"),
            ft.Text("These built-in alerts, and any alarm with \"Send to phone\" ticked (Alarms tab).",
                    size=12, color=HINT),
            ft.Row(list(self.boxes.values()), spacing=16),
            ft.Row([self.repeat,
                    ft.Text("The same call on the same band goes at most once in this time.", size=12, color=HINT)],
                   spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([ft.Button(content=ft.Text("Save"), icon=ft.Icons.SAVE, on_click=self._save), self.note],
                   spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=10, scroll=ft.ScrollMode.AUTO)

    def read(self) -> N.NotifySettings | str:
        try:
            repeat = float((self.repeat.value or "0").strip())
        except ValueError:
            return "Repeat minutes must be a number"
        if repeat < 0:
            return "Repeat minutes can't be negative"
        phone = (self.wa_phone.value or "").strip()
        if self.wa_on.value and phone and not phone.startswith("+"):
            return "Start the WhatsApp number with + and the country code, e.g. +15551234567"
        return N.NotifySettings(
            whatsapp_on=bool(self.wa_on.value), whatsapp_phone=phone, whatsapp_key=(self.wa_key.value or "").strip(),
            ntfy_on=bool(self.nt_on.value), ntfy_topic=(self.nt_topic.value or "").strip(),
            ntfy_server=(self.nt_server.value or "").strip() or N.NTFY_SERVER,
            repeat_min=repeat, builtins=[k for k, b in self.boxes.items() if b.value])

    def _say(self, where: ft.Text, text: str, ok: bool) -> None:
        where.value = text
        where.color = ft.Colors.SECONDARY if ok else ft.Colors.ERROR

    def _save(self, e) -> None:
        cfg = self.read()
        if isinstance(cfg, str):
            self._say(self.note, cfg, False)
        else:
            self.save(cfg)
            on = [N.NAMES[c] for c in cfg.channels()]
            self._say(self.note, "Saved. Sending to " + " and ".join(on) + "." if on
                      else "Saved. Nothing is sent: turn on WhatsApp or ntfy and fill it in.", True)
        self.page.update()

    def _make_topic(self, e) -> None:
        base = "".join(ch for ch in (self.callsign or "").split("-")[0].lower() if ch.isalnum())
        self.nt_topic.value = f"lrspots-{base + '-' if base else ''}{secrets.token_hex(4)}"
        self.page.update()

    async def _test(self, channel: str) -> None:
        note = self.wa_note if channel == "whatsapp" else self.nt_note
        cfg = self.read()
        if isinstance(cfg, str):
            self._say(note, cfg, False)
            self.page.update()
            return
        missing = (channel == "whatsapp" and not (cfg.whatsapp_phone and cfg.whatsapp_key)) or \
                  (channel == "ntfy" and not cfg.ntfy_topic)
        if missing:
            self._say(note, "Fill in the number and key first." if channel == "whatsapp"
                      else "Fill in a topic first.", False)
            self.page.update()
            return
        self._say(note, "Sending...", True)
        self.page.update()
        (_, err), = await asyncio.to_thread(N.send_now, cfg, *TEST, channel)
        self._say(note, f"Couldn't send: {err}" if err else "Sent. Check your phone (and press Save to keep these).",
                  err is None)
        self.page.update()
