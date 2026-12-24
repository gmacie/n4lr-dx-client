"""Phone notifications: send an alert to Telegram (your own bot), ntfy, or
WhatsApp (through CallMeBot; not offered while CallMeBot is full).

What goes out:
  - an alarm with "Send to phone" ticked (action {"type": "notify"})
  - the built-in alerts ticked in Settings > Notifications (ATNO, ATNO MODE,
    Challenge, Watch, FFMA, VUCC)

The same call on the same band goes out at most once per `repeat_min`
minutes, so a busy DXpedition doesn't flood the phone. Messages are sent one
at a time from a background thread; a failure is logged, never raised.

Telegram: your own bot. In Telegram, message @BotFather, send /newbot and
pick a name; it gives you the bot's token. Then open your bot and press
Start (or send it anything): find_chat_id() reads your chat ID from that.
  https://api.telegram.org/bot<token>/sendMessage  (chat_id, text)

WhatsApp: the free CallMeBot service, personal use only. On the phone, add
CallMeBot as a contact and send it "I allow callmebot to send me messages";
it replies with an API key.
  https://api.callmebot.com/whatsapp.php?phone=+15551234567&text=...&apikey=123456

ntfy: install the ntfy app and subscribe to a topic name that's hard to
guess (anyone who knows it can read it). Sent with a POST to
https://ntfy.sh/<topic>, or your own ntfy server.
"""

from __future__ import annotations

import logging
import queue
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

from engine import Spot, Trigger

log = logging.getLogger(__name__)

NOTIFY_ACTION = "notify"  # alarm action: {"type": "notify"}
BUILTINS = ("atno", "atno_mode", "challenge", "watch", "ffma", "vucc")  # the ones you can tick
BUILTIN_NAMES = {"atno": "ATNO", "atno_mode": "ATNO MODE", "challenge": "Challenge", "watch": "Watch",
                 "ffma": "FFMA", "vucc": "VUCC"}
CALLMEBOT_URL = "https://api.callmebot.com/whatsapp.php"
TELEGRAM_API = "https://api.telegram.org"
# CallMeBot isn't taking new numbers ("the bot is currently full"), so WhatsApp is
# off the Notifications page and never sent until this is True again
WHATSAPP_OFFERED = False
NTFY_SERVER = "https://ntfy.sh"
TIMEOUT_S = 20


@dataclass
class NotifySettings:
    telegram_on: bool = False
    telegram_token: str = ""  # from @BotFather: 123456789:AAE...
    telegram_chat: str = ""  # your chat ID with the bot (Find my chat ID)
    whatsapp_on: bool = False
    whatsapp_phone: str = ""  # with country code: +15551234567
    whatsapp_key: str = ""  # CallMeBot's API key
    ntfy_on: bool = False
    ntfy_server: str = NTFY_SERVER
    ntfy_topic: str = ""
    repeat_min: float = 30.0  # the same call on the same band: at most once per this many minutes
    builtins: list[str] = field(default_factory=lambda: ["atno", "atno_mode"])

    @classmethod
    def from_dict(cls, d: dict | None) -> "NotifySettings":
        d = d or {}
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    def channels(self) -> list[str]:
        """The channels that are on and filled in."""
        out = []
        if self.telegram_on and self.telegram_token.strip() and self.telegram_chat.strip():
            out.append("telegram")
        if WHATSAPP_OFFERED and self.whatsapp_on and self.whatsapp_phone.strip() and self.whatsapp_key.strip():
            out.append("whatsapp")
        if self.ntfy_on and self.ntfy_topic.strip():
            out.append("ntfy")
        return out


def wants(trigger: Trigger, builtins, spot: Spot | None = None) -> bool:
    """Does this trigger send to the phone? Alarms: their own tick; built-ins:
    Settings; the Watch list also per call (its Phone box)."""
    if trigger.id.startswith("user-"):
        return any(isinstance(a, dict) and a.get("type") == NOTIFY_ACTION for a in trigger.actions)
    if trigger.id in set(builtins):
        return True
    if trigger.id == "watch" and spot is not None:
        from app.history import watch_wants  # noqa: PLC0415 (the same call/band match as History)

        return watch_wants(trigger, spot, "phone")
    return False


def message(spot: Spot, labels: list[str], country: str | None = None) -> tuple[str, str]:
    """(title, body): "ATNO CW: 3Y0J" / "14025.0 20m CW  Bouvet  de K1ABC  UP 2"."""
    title = f"{', '.join(labels)}: {spot.dx_call}" if labels else spot.dx_call
    parts = [f"{spot.freq_khz:.1f}", spot.band or "", spot.mode or ""]
    body = " ".join(p for p in parts if p)
    if country:
        body += f"  {country}"
    if spot.spotter:
        body += f"  de {spot.spotter}"
    if (spot.comment or "").strip():
        body += f"  {spot.comment.strip()}"
    return title, body


class Throttle:
    """The same call on the same band at most once per `minutes`."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._last: dict[tuple[str, str], float] = {}

    def allow(self, call: str, band: str, minutes: float) -> bool:
        now = self._clock()
        key = ((call or "").upper(), (band or "").lower())
        last = self._last.get(key)
        if last is not None and now - last < minutes * 60:
            return False
        self._last[key] = now
        if len(self._last) > 5000:  # forget the oldest
            cutoff = now - max(minutes, 1) * 60
            self._last = {k: v for k, v in self._last.items() if v >= cutoff}
        return True


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "LRspots"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:  # noqa: S310 (https only)
        return r.read(2000).decode("utf-8", "replace")


def _post(url: str, data: bytes, headers: dict) -> str:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "LRspots", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:  # noqa: S310
        return r.read(2000).decode("utf-8", "replace")


def whatsapp_url(cfg: NotifySettings, text: str) -> str:
    phone = cfg.whatsapp_phone.strip().replace(" ", "").replace("-", "")
    q = urllib.parse.urlencode({"phone": phone, "text": text, "apikey": cfg.whatsapp_key.strip()})
    return f"{CALLMEBOT_URL}?{q}"


def ntfy_url(cfg: NotifySettings) -> str:
    server = (cfg.ntfy_server.strip() or NTFY_SERVER).rstrip("/")
    if "://" not in server:
        server = "https://" + server
    return f"{server}/{urllib.parse.quote(cfg.ntfy_topic.strip(), safe='')}"


def _header(text: str) -> str:
    """HTTP headers are latin-1: drop what can't go (ntfy also takes the body as UTF-8)."""
    return text.encode("latin-1", "replace").decode("latin-1")


def send_whatsapp(cfg: NotifySettings, title: str, body: str, get=_get) -> None:
    reply = get(whatsapp_url(cfg, f"*{title}*\n{body}"))
    low = reply.lower()
    ok = "queued" in low or "sent" in low
    if "apikey is invalid" in low or ("error" in low and not ok):
        text = re.sub(r"<[^>]+>", " ", reply)  # CallMeBot answers with a little web page
        raise RuntimeError(" ".join(text.split())[:200] or "CallMeBot refused it")


def send_ntfy(cfg: NotifySettings, title: str, body: str, post=_post) -> None:
    post(ntfy_url(cfg), body.encode("utf-8"), {"Title": _header(title), "Tags": "radio"})


class TelegramError(RuntimeError):
    pass


def _telegram(token: str, method: str, params: dict | None = None, call=None) -> dict:
    """One Bot API call; returns its "result" or raises TelegramError with Telegram's reason."""
    import json  # noqa: PLC0415

    token = (token or "").strip()
    if not token or ":" not in token:
        raise TelegramError("that doesn't look like a bot token (it has a colon: 123456789:AAE...)")
    url = f"{TELEGRAM_API}/bot{token}/{method}"
    data = json.dumps(params or {}).encode("utf-8")
    try:
        if call is not None:
            text = call(url, data)
        else:
            text = _post(url, data, {"Content-Type": "application/json"})
    except urllib.error.HTTPError as e:  # Telegram answers errors with JSON too
        try:
            text = e.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            raise TelegramError(f"HTTP {e.code}") from e
    try:
        reply = json.loads(text)
    except ValueError as e:
        raise TelegramError("Telegram sent something unexpected") from e
    if not reply.get("ok"):
        why = reply.get("description") or "refused"
        if reply.get("error_code") == 401:
            why = "Telegram doesn't know that bot token (check you copied all of it)"
        elif "chat not found" in why.lower():
            why = "chat not found: open your bot in Telegram, press Start, then Find my chat ID"
        raise TelegramError(why)
    return reply.get("result")


def send_telegram(cfg: NotifySettings, title: str, body: str, call=None) -> None:
    _telegram(cfg.telegram_token, "sendMessage",
              {"chat_id": cfg.telegram_chat.strip(), "text": f"{title}\n{body}", "disable_web_page_preview": True},
              call=call)


def find_chat_id(token: str, call=None) -> tuple[str, str]:
    """(chat ID, who) from the newest message to the bot: press Start on your bot first."""
    updates = _telegram(token, "getUpdates", {"limit": 20}, call=call) or []
    for u in reversed(updates):
        msg = u.get("message") or u.get("edited_message") or u.get("my_chat_member") or {}
        chat = msg.get("chat") or {}
        if "id" in chat:
            who = chat.get("username") or " ".join(x for x in (chat.get("first_name"), chat.get("last_name")) if x)
            return str(chat["id"]), who or chat.get("title") or ""
    raise TelegramError("no message to the bot yet: open your bot in Telegram, press Start (or send it "
                        "anything), then try again")


SENDERS = {"telegram": send_telegram, "whatsapp": send_whatsapp, "ntfy": send_ntfy}
NAMES = {"telegram": "Telegram", "whatsapp": "WhatsApp", "ntfy": "ntfy"}


def send_now(cfg: NotifySettings, title: str, body: str, only: str | None = None) -> list[tuple[str, str | None]]:
    """Send straight away (the Send test buttons): [(channel, error or None)]."""
    out = []
    for ch in ([only] if only else cfg.channels()):
        try:
            SENDERS[ch](cfg, title, body)
            out.append((ch, None))
        except Exception as e:  # noqa: BLE001 (reported to the user)
            out.append((ch, str(e) or type(e).__name__))
    return out


class Notifier:
    """Sends in the background, one message at a time."""

    def __init__(self, settings: Callable[[], NotifySettings], clock: Callable[[], float] = time.monotonic,
                 start: bool = True):
        self.settings = settings
        self.throttle = Throttle(clock)
        self.sent = 0
        self.last_error = ""
        self._q: queue.Queue = queue.Queue(maxsize=200)
        if start:
            threading.Thread(target=self._run, name="notify", daemon=True).start()

    def on_alerts(self, spot: Spot, triggers: list[Trigger], label: Callable[[Trigger], str],
                  country: str | None = None) -> bool:
        """Queue a message for the triggers that send to the phone. True if queued."""
        cfg = self.settings()
        if not cfg.channels():
            return False
        chosen = [t for t in triggers if wants(t, cfg.builtins, spot)]
        if not chosen or not self.throttle.allow(spot.dx_call, spot.band, cfg.repeat_min):
            return False
        labels = list(dict.fromkeys(label(t) for t in chosen))
        try:
            self._q.put_nowait(message(spot, labels, country))
        except queue.Full:
            log.warning("notify: too many waiting, dropped %s", spot.dx_call)
            return False
        return True

    def _run(self) -> None:
        while True:
            title, body = self._q.get()
            for ch, err in send_now(self.settings(), title, body):
                if err:
                    self.last_error = f"{NAMES[ch]}: {err}"
                    log.warning("notify %s failed: %s (%s)", ch, err, title)
                else:
                    self.sent += 1
                    log.info("notify %s: %s", ch, title)
            time.sleep(1)  # CallMeBot asks for a gap between messages
