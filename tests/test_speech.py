from types import SimpleNamespace

from services import speech


def spot(call, band="20m", mode="CW"):
    return SimpleNamespace(dx_call=call, band=band, mode=mode, freq_khz=14025.0)


def test_calls_are_spelled_out():
    assert speech.spell_call("VP8PJ") == "V P 8 P J"
    assert speech.spell_call("w5ue/p") == "W 5 U E stroke P"


def test_band_is_said_in_meters():
    assert speech.say_band("20m") == "20 meters"
    assert speech.say_band("70cm") == "70 centimeters"
    assert speech.say_band(None) == ""


def test_alert_text_fills_the_template():
    assert speech.alert_text("{call} on {band}", spot("3W9A")) == "3 W 9 A on 20 meters"
    assert speech.alert_text("{call} {mode} {freq}", spot("RI1FJL")) == "R I 1 F J L CW 14025.0"
    assert speech.alert_text("{call} {nonsense}", spot("K1A")) == "K 1 A"


def test_backlog_is_capped():
    s = speech.Speaker.__new__(speech.Speaker)
    import queue
    s._q, s.available = queue.Queue(), True
    for i in range(10):
        s.say(f"line {i}")
    assert s._q.qsize() == speech.MAX_BACKLOG
    assert s._q.get() == "line 6"
