"""Phone notifications: send an alert to WhatsApp (through CallMeBot) or ntfy.

What goes out:
  - an alarm with "Send to phone" ticked (action {"type": "notify"})
  - the built-in alerts ticked in Settings > Notifications (ATNO, ATNO MODE,
    Challenge, Watch, FFMA, VUCC)

The same call on the same band goes out at most once per `repeat_min`
minutes, so a busy DXpedition doesn't flood the phone. Messages are sent one
at a time from a background thread; a failure is logged, never raised.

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
NTFY_SERVER = "https://ntfy.sh"
TIMEOUT_S = 20


@dataclass
class NotifySettings:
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
        if self.whatsapp_on and self.whatsapp_phone.strip() and self.whatsapp_key.strip():
            out.append("whatsapp")
        if self.ntfy_on and self.ntfy_topic.strip():
            out.append("ntfy")
        return out


def wants(trigger: Trigger, builtins) -> bool:
    """Does this trigger send to the phone? Alarms: their own tick; built-ins: Settings."""
    if trigger.id.startswith("user-"):
        return any(isinstance(a, dict) and a.get("type") == NOTIFY_ACTION for a in trigger.actions)
    return trigger.id in set(builtins)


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


SENDERS = {"whatsapp": send_whatsapp, "ntfy": send_ntfy}
NAMES = {"whatsapp": "WhatsApp", "ntfy": "ntfy"}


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
        chosen = [t for t in triggers if wants(t, cfg.builtins)]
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
