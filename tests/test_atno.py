from pathlib import Path

import pytest

from app.controller import Controller, alert_label
from app.starter_triggers import RED_400, apply_switches, starter_triggers
from engine import CtyDat, Logbook, NeedsProvider, Spot, Trigger
from services.lotw_users import LotwUsers

DATA = Path(__file__).with_name("data")
JA, VE = 339, 1


@pytest.fixture(scope="module")
def cty():
    return CtyDat(DATA / "cty_sample.dat")


def make(cty, lb, show_dxcc=True):
    ts = apply_switches(starter_triggers(), False, False, show_dxcc)
    c = Controller(ts, cty, NeedsProvider(lb), LotwUsers(), clock=lambda: 1000.0)
    return c


def row(c, call, freq, comment):
    c.on_spot(Spot(dx_call=call, freq_khz=freq, spotter="W3LPL-#", comment=comment))
    r = c.visible_rows()[0]
    names = {t.id: t.name for t in c.triggers}
    return r, [alert_label(h, names[h], r.spot) for h in r.hits]


def test_atno_replaces_challenge(cty):
    r, labels = row(make(cty, Logbook()), "JA1ABC", 14025, "CW 10 dB")
    assert labels == ["ATNO"] and r.color == RED_400


def test_atno_worked_not_confirmed_says_w(cty):
    lb = Logbook()
    lb.add_qso(dxcc=JA, band="40m", mode_group="CW", confirmed=False)  # e.g. from your ADIF
    r, labels = row(make(cty, lb), "JA1ABC", 14025, "CW 10 dB")
    assert labels == ["ATNO - W"]


def test_atno_mode_and_its_w(cty):
    lb = Logbook()
    lb.add_qso(dxcc=JA, band="20m", mode_group="CW", confirmed=True)
    c = make(cty, lb)
    r, labels = row(c, "JA1ABC", 14074, "FT8 -10 dB")  # digital not confirmed, never worked
    assert labels == ["ATNO DIGI"] and r.color == RED_400
    lb.add_qso(dxcc=JA, band="40m", mode_group="DIGI", confirmed=False)
    r, labels = row(c, "JA1ABD", 14074, "FT8 -10 dB")
    assert labels == ["ATNO DIGI - W"]


def test_confirmed_mode_leaves_challenge(cty):
    lb = Logbook()
    lb.add_qso(dxcc=JA, band="20m", mode_group="CW", confirmed=True)
    r, labels = row(make(cty, lb), "JA1ABC", 7025, "CW 10 dB")  # 40m slot needed, CW confirmed
    assert labels == ["Challenge"]


def test_dxcc_switch_off_turns_atno_off(cty):
    r, labels = row(make(cty, Logbook(), show_dxcc=False), "JA1ABC", 14025, "CW 10 dB")
    assert labels == ["Challenge"]


def test_older_alerts_file_gets_atno():
    old = [t for t in starter_triggers() if not t.id.startswith("atno")]
    ids = [t.id for t in apply_switches(old, False, False, True)]
    assert "atno" in ids and "atno_mode" in ids


def test_older_files_get_the_new_colours():
    from app.starter_triggers import AMBER_200
    old = []
    for t in starter_triggers():  # as saved by 0.9.18: Watch red, ATNO purple
        colour = {"watch": "#EF5350", "atno": "#AB47BC", "atno_mode": "#AB47BC"}.get(t.id)
        if colour:
            t = Trigger(id=t.id, name=t.name, conditions=t.conditions,
                        actions=[{**a, "color": colour} if a.get("type") == "highlight" else a for a in t.actions])
        old.append(t)
    got = {t.id: next(a["color"] for a in t.actions if a.get("type") == "highlight")
           for t in apply_switches(old, False, False, True) if t.id in ("watch", "atno", "atno_mode")}
    assert got == {"watch": AMBER_200, "atno": RED_400, "atno_mode": RED_400}


def test_any_atno_beats_alarms_and_watch(cty):
    from app import alerts as A
    from app.starter_triggers import AMBER_200
    lb = Logbook()
    lb.add_qso(dxcc=JA, band="20m", mode_group="CW", confirmed=True)
    alarm = A.AlertForm(name="Any 20m", bands=["20m"], color="#26A69A")
    ts = A.with_user_alerts(apply_switches(starter_triggers(watch=["JA1W"]), False, False, True), [alarm])
    c = Controller(ts, cty, NeedsProvider(lb), LotwUsers(), clock=lambda: 1000.0)
    c.on_spot(Spot(dx_call="JA1ABC", freq_khz=14074, spotter="W3LPL", comment="FT8 -10 dB"))
    r = c.visible_rows()[0]
    assert r.color == RED_400 and r.hits[0] == "atno_mode" and alarm.id in r.hits  # alarm still listed
    c.on_spot(Spot(dx_call="JA1W", freq_khz=14074, spotter="W3LPL", comment="FT8"))
    r = c.visible_rows()[0]
    assert r.color == RED_400 and "watch" in r.hits and r.show_always  # still always shown
    c.on_spot(Spot(dx_call="JA1W", freq_khz=14025, spotter="W3LPL", comment="CW"))  # nothing needed
    assert c.visible_rows()[0].color == AMBER_200


def test_atno_mode_names_the_mode(cty):
    lb = Logbook()
    lb.add_qso(dxcc=JA, band="20m", mode_group="DIGI", confirmed=True)
    c = make(cty, lb)
    assert row(c, "JA1ABC", 14025, "CW 10 dB")[1] == ["ATNO CW"]
    assert row(c, "JA1ABD", 14195, "SSB 59")[1] == ["ATNO SSB"]
