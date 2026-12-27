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


def test_mute_keeps_alarms_quiet_but_not_tests():
    from services.speech import Speaker
    sp = Speaker.__new__(Speaker)  # no backend or thread: just the queue
    import queue
    sp._q, sp._proc, sp.available, sp.muted = queue.Queue(), None, True, False
    sp.alert("VP8PJ on 20 meters")
    assert sp._q.qsize() == 1
    sp.set_muted(True)
    assert sp._q.qsize() == 0  # what was waiting is dropped
    sp.alert("3Y0J on 15 meters")
    assert sp._q.qsize() == 0
    sp.say("Voice alerts are working")  # the Test buttons still speak
    assert sp._q.qsize() == 1
    sp.set_muted(False)
    sp.alert("3Y0J on 15 meters")
    assert sp._q.qsize() == 2


def test_close_stops_a_running_speech_process(tmp_path):
    import subprocess, sys
    from services.speech import Speaker
    sp = Speaker.__new__(Speaker)
    sp._proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], stdin=subprocess.PIPE,
                                text=True)
    sp.close()
    assert sp._proc.poll() is not None  # gone, not left running


def test_linux_voices(monkeypatch):
    import services.speech as sp

    monkeypatch.setattr(sp.sys, "platform", "linux")
    have = set()
    monkeypatch.setattr(sp.shutil, "which", lambda n: f"/usr/bin/{n}" if n in have else None)
    assert sp.Speaker._find_backend() is None  # nothing to speak with: voice alerts are off
    have.add("spd-say")
    assert sp.Speaker._find_backend() == ("each", ["spd-say", "--wait"])
    have.add("espeak-ng")
    assert sp.Speaker._find_backend() == ("each", ["espeak-ng"])  # first choice
