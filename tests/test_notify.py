import json
import urllib.parse

import pytest

from app.alerts import AlertForm
from engine import Spot, Trigger
from services import notify as N
from services.settings import Settings


def spot(call="3Y0J", band="20m"):
    s = Spot(dx_call=call, freq_khz=14025.0, spotter="W3LPL", comment="UP 2")
    s.band, s.mode = band, "CW"
    return s


@pytest.fixture(autouse=True)
def whatsapp_offered(monkeypatch):
    monkeypatch.setattr(N, "WHATSAPP_OFFERED", True)  # the code still works; only the page hides it


def cfg(**kw):
    base = dict(whatsapp_on=True, whatsapp_phone="+15551234567", whatsapp_key="123456",
                ntfy_on=True, ntfy_topic="lrspots-n4lr-ab12")
    return N.NotifySettings(**{**base, **kw})


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def test_channels_need_to_be_on_and_filled_in():
    assert cfg().channels() == ["whatsapp", "ntfy"]
    assert cfg(whatsapp_key="").channels() == ["ntfy"]
    assert cfg(ntfy_on=False).channels() == ["whatsapp"]
    assert N.NotifySettings().channels() == []


def test_settings_round_trip_and_default():
    c = cfg(repeat_min=15, builtins=["atno"])
    assert N.NotifySettings.from_dict(c.to_dict()) == c
    assert N.NotifySettings.from_dict({"junk": 1}).builtins == ["atno", "atno_mode"]
    assert Settings().notify == {}


def test_who_sends_alarms_by_their_tick_builtins_by_settings():
    alarm = AlertForm(name="Pacific", bands=["20m"], notify=True).to_trigger()
    assert alarm.id.startswith("user-") and N.wants(alarm, [])
    assert not N.wants(AlertForm(name="Quiet", bands=["20m"]).to_trigger(), ["atno"])
    assert N.wants(Trigger(id="atno", name="ATNO"), ["atno"])
    assert not N.wants(Trigger(id="challenge", name="Challenge"), ["atno"])
    assert not N.wants(Trigger(id="voice", name="Voice"), list(N.BUILTINS))


def test_alarm_form_keeps_the_tick():
    t = AlertForm(name="P", bands=["20m"], notify=True).to_trigger()
    assert {"type": "notify"} in t.actions and AlertForm.from_trigger(t).notify


def test_message():
    title, body = N.message(spot(), ["ATNO CW"], "Bouvet I.")
    assert title == "ATNO CW: 3Y0J"
    assert body == "14025.0 20m CW  Bouvet I.  de W3LPL  UP 2"


def test_throttle_per_call_and_band():
    clock = Clock()
    th = N.Throttle(clock)
    assert th.allow("3Y0J", "20m", 30)
    assert not th.allow("3y0j", "20M", 30)
    assert th.allow("3Y0J", "40m", 30) and th.allow("VP8A", "20m", 30)
    clock.t = 30 * 60
    assert th.allow("3Y0J", "20m", 30)


def test_notifier_queues_once_with_labels():
    clock = Clock()
    n = N.Notifier(lambda: cfg(builtins=["atno"]), clock=clock, start=False)
    atno = Trigger(id="atno", name="ATNO")
    assert n.on_alerts(spot(), [atno, Trigger(id="challenge", name="Challenge")], lambda t: "ATNO CW", "Bouvet I.")
    assert n._q.get_nowait() == ("ATNO CW: 3Y0J", "14025.0 20m CW  Bouvet I.  de W3LPL  UP 2")
    assert not n.on_alerts(spot(), [atno], lambda t: t.name)  # repeat limit
    assert not n.on_alerts(spot("VP8A"), [Trigger(id="challenge", name="Challenge")], lambda t: t.name)


def test_notifier_does_nothing_without_a_channel():
    n = N.Notifier(lambda: N.NotifySettings(), start=False)
    assert not n.on_alerts(spot(), [Trigger(id="atno", name="ATNO")], lambda t: t.name)


def test_whatsapp_url():
    q = urllib.parse.parse_qs(urllib.parse.urlparse(N.whatsapp_url(cfg(whatsapp_phone="+1 555-123-4567"), "hi")).query)
    assert q == {"phone": ["+15551234567"], "text": ["hi"], "apikey": ["123456"]}


def test_whatsapp_reports_callmebot_errors():
    N.send_whatsapp(cfg(), "t", "b", get=lambda url: "<p>Message queued. You will receive it in a few seconds.</p>")
    with pytest.raises(RuntimeError, match="APIKey is invalid"):
        N.send_whatsapp(cfg(), "t", "b", get=lambda url: "<b>APIKey is invalid.</b> Check it")


def test_ntfy_post():
    sent = {}

    def post(url, data, headers):
        sent.update(url=url, data=data, headers=headers)
        return "{}"
    N.send_ntfy(cfg(ntfy_server="ntfy.example.org/"), "ATNO CW: 3Y0J", "14025.0 20m CW  Ñandú", post=post)
    assert sent["url"] == "https://ntfy.example.org/lrspots-n4lr-ab12"
    assert sent["data"].decode("utf-8").endswith("Ñandú")
    assert sent["headers"]["Title"] == "ATNO CW: 3Y0J"


def test_send_now_reports_each_channel(monkeypatch):
    monkeypatch.setitem(N.SENDERS, "whatsapp", lambda c, t, b: None)
    monkeypatch.setitem(N.SENDERS, "ntfy", lambda c, t, b: (_ for _ in ()).throw(OSError("no route")))
    assert N.send_now(cfg(), "t", "b") == [("whatsapp", None), ("ntfy", "no route")]
    assert N.send_now(cfg(), "t", "b", only="whatsapp") == [("whatsapp", None)]



TOKEN = "123456789:AAEhBOweik6ad9r_QXMENQjcrGbqCr4K-bs"


def test_telegram_first_and_whatsapp_off_while_callmebot_is_full(monkeypatch):
    c = cfg(telegram_on=True, telegram_token=TOKEN, telegram_chat="987654321")
    assert c.channels() == ["telegram", "whatsapp", "ntfy"]
    monkeypatch.setattr(N, "WHATSAPP_OFFERED", False)
    assert c.channels() == ["telegram", "ntfy"]
    assert cfg(telegram_on=True, telegram_token=TOKEN).channels()[0] != "telegram"  # no chat ID yet


def test_telegram_send():
    sent = {}

    def call(url, data):
        sent.update(url=url, body=json.loads(data))
        return '{"ok":true,"result":{"message_id":5}}'
    N.send_telegram(cfg(telegram_token=TOKEN, telegram_chat="987654321"), "ATNO CW: 3Y0J", "14025.0 20m CW", call=call)
    assert sent["url"] == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert sent["body"]["chat_id"] == "987654321" and sent["body"]["text"] == "ATNO CW: 3Y0J\n14025.0 20m CW"


def test_telegram_errors_say_what_to_do():
    with pytest.raises(N.TelegramError, match="bot token"):
        N.send_telegram(cfg(telegram_token="nonsense", telegram_chat="1"), "t", "b", call=lambda u, d: "")
    with pytest.raises(N.TelegramError, match="doesn't know that bot token"):
        N.send_telegram(cfg(telegram_token=TOKEN, telegram_chat="1"), "t", "b",
                        call=lambda u, d: '{"ok":false,"error_code":401,"description":"Unauthorized"}')
    with pytest.raises(N.TelegramError, match="press Start"):
        N.send_telegram(cfg(telegram_token=TOKEN, telegram_chat="1"), "t", "b",
                        call=lambda u, d: '{"ok":false,"error_code":400,"description":"Bad Request: chat not found"}')


def test_find_chat_id_uses_the_newest_message():
    reply = {"ok": True, "result": [
        {"update_id": 1, "message": {"chat": {"id": 111, "first_name": "Old"}, "text": "/start"}},
        {"update_id": 2, "message": {"chat": {"id": 987654321, "first_name": "Gordy", "username": "n4lr"},
                                     "text": "/start"}}]}
    assert N.find_chat_id(TOKEN, call=lambda u, d: json.dumps(reply)) == ("987654321", "n4lr")
    with pytest.raises(N.TelegramError, match="press Start"):
        N.find_chat_id(TOKEN, call=lambda u, d: '{"ok":true,"result":[]}')
