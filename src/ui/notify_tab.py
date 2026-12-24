"""Settings > Notifications: send alerts to your phone (Telegram, ntfy; WhatsApp while CallMeBot has room)."""

from __future__ import annotations

import asyncio
import secrets
from typing import Callable

import flet as ft

from services import notify as N

HINT = ft.Colors.ON_SURFACE_VARIANT
CALLMEBOT_HELP = "https://www.callmebot.com/blog/free-api-whatsapp-messages/"
NTFY_HELP = "https://ntfy.sh"
TELEGRAM_HELP = "https://core.telegram.org/bots/features#botfather"
BOTFATHER = "https://t.me/BotFather"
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
        self.tg_on = ft.Switch(label="Send to Telegram", value=c.telegram_on)
        self.tg_token = ft.TextField(label="Bot token (from BotFather)", value=c.telegram_token, width=380,
                                     dense=True, password=True, can_reveal_password=True,
                                     hint_text="123456789:AAE...")
        self.tg_chat = ft.TextField(label="Your chat ID", value=c.telegram_chat, width=170, dense=True)
        self.tg_note = ft.Text("", size=12)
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
        self.boxes = {k: ft.Checkbox(label=N.BUILTIN_NAMES[k], value=k in c.builtins,
                                     tooltip="Every call on the Watch list. For just some calls, leave this off\n"
                                             "and tick Phone on those lines on the Watch tab." if k == "watch"
                                     else None) for k in N.BUILTINS}
        self.note = ft.Text("", size=12)

        self.control = ft.Column([
            ft.Text("Send alerts to your phone, so you hear about a new one when you're away from the radio. "
                    "LRspots has to be running and connected to the cluster.", size=13, color=HINT),
            _section("Telegram"),
            ft.Text("Free, Android and iPhone, through your own Telegram bot (it only talks to you).",
                    size=12, color=HINT),
            ft.Text("1.  In Telegram, open BotFather, send /newbot, and pick a name and a username ending in "
                    "\"bot\". It replies with your bot's token: paste it here.\n"
                    "2.  Open your new bot (BotFather sends you its link) and press Start.\n"
                    "3.  Press Find my chat ID here, then Send test, then Save.", size=12, color=HINT),
            ft.Row([self.tg_on, _link("Open BotFather", BOTFATHER), _link("Telegram's help on bots", TELEGRAM_HELP)],
                   spacing=16, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.tg_token,
                    ft.TextButton(content=ft.Text("Find my chat ID"), icon=ft.Icons.PERSON_SEARCH,
                                  on_click=lambda e: self.page.run_task(self._find_chat)),
                    self.tg_chat,
                    ft.OutlinedButton(content=ft.Text("Send test"), icon=ft.Icons.SEND,
                                      on_click=lambda e: self.page.run_task(self._test, "telegram"))],
                   spacing=12, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.tg_note,
            _section("ntfy"),
            ft.Text("Free, no account at all, Android and iPhone. Install the ntfy app on your phone, tap + and subscribe to the same topic "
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
            # WhatsApp (CallMeBot) is back when notify.WHATSAPP_OFFERED is
            *([_section("WhatsApp"),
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
                self.wa_note] if N.WHATSAPP_OFFERED else []),
            _section("What to send"),
            ft.Text("These built-in alerts, any alarm with \"Send to phone\" ticked (Alarms tab), and Watch list "
                    "calls with Phone ticked (Watch tab). Ticking Watch here sends every Watch list call.",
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
        if N.WHATSAPP_OFFERED and self.wa_on.value and phone and not phone.startswith("+"):
            return "Start the WhatsApp number with + and the country code, e.g. +15551234567"
        return N.NotifySettings(
            telegram_on=bool(self.tg_on.value), telegram_token=(self.tg_token.value or "").strip(),
            telegram_chat=(self.tg_chat.value or "").strip(),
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
                      else "Saved. Nothing is sent: turn on Telegram or ntfy and fill it in.", True)
        self.page.update()

    def _make_topic(self, e) -> None:
        base = "".join(ch for ch in (self.callsign or "").split("-")[0].lower() if ch.isalnum())
        self.nt_topic.value = f"lrspots-{base + '-' if base else ''}{secrets.token_hex(4)}"
        self.page.update()

    async def _find_chat(self) -> None:
        token = (self.tg_token.value or "").strip()
        if not token:
            self._say(self.tg_note, "Paste your bot's token first (BotFather sends it).", False)
            self.page.update()
            return
        self._say(self.tg_note, "Looking...", True)
        self.page.update()
        try:
            chat, who = await asyncio.to_thread(N.find_chat_id, token)
        except Exception as e:  # noqa: BLE001 (shown to the user)
            self._say(self.tg_note, f"Couldn't find it: {e}", False)
        else:
            self.tg_chat.value = chat
            self.tg_on.value = True
            self._say(self.tg_note, f"Found your chat{f' with {who}' if who else ''}: {chat}. "
                                    "Press Send test, then Save.", True)
        self.page.update()

    async def _test(self, channel: str) -> None:
        note = {"whatsapp": self.wa_note, "telegram": self.tg_note}.get(channel, self.nt_note)
        cfg = self.read()
        if isinstance(cfg, str):
            self._say(note, cfg, False)
            self.page.update()
            return
        missing = {"whatsapp": "" if cfg.whatsapp_phone and cfg.whatsapp_key else "Fill in the number and key first.",
                   "telegram": "" if cfg.telegram_token and cfg.telegram_chat else
                               "Fill in the bot token and your chat ID first (Find my chat ID).",
                   "ntfy": "" if cfg.ntfy_topic else "Fill in a topic first."}[channel]
        if missing:
            self._say(note, missing, False)
            self.page.update()
            return
        self._say(note, "Sending...", True)
        self.page.update()
        (_, err), = await asyncio.to_thread(N.send_now, cfg, *TEST, channel)
        self._say(note, f"Couldn't send: {err}" if err else "Sent. Check your phone (and press Save to keep these).",
                  err is None)
        self.page.update()
