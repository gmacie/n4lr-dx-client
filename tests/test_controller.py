from pathlib import Path

import pytest

from app.controller import Controller, text_color_for
from app.starter_triggers import AMBER_200, ORANGE_400, RED_400, starter_triggers
from engine import CtyDat, Logbook, NeedsProvider, Spot
from services.lotw_users import LotwUsers

DATA = Path(__file__).with_name("data")


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture(scope="module")
def cty():
    return CtyDat(DATA / "cty_sample.dat")


@pytest.fixture
def ctl(cty):
    lb = Logbook()
    lb.add_qso(dxcc=339, band="20m", mode_group="CW", confirmed=True)  # JA confirmed on 20m only
    lb.add_qso(dxcc=291, band="20m", mode_group="CW", confirmed=True)  # USA confirmed on 20m
    users = LotwUsers()
    users.parse("CALL,DATE,TIME\nJA1ABC,2026-11-30,00:00:00\n")
    clock = Clock()
    c = Controller(starter_triggers(watch=["3W9A", "W5UE"], voice=["RI1FJL"]), cty, NeedsProvider(lb),
                   users, pinned_minutes=15, clock=clock)
    c.clock = clock
    return c


def sp(call, freq, comment="CW 10 dB"):
    return Spot(dx_call=call, freq_khz=freq, spotter="W3LPL-#", comment=comment)


def test_text_color():
    assert text_color_for(AMBER_200) == "#000000"
    assert text_color_for(RED_400) == "#FFFFFF"
    assert text_color_for(None) is None


def test_plain_spot(ctl):
    ctl.on_spot(sp("JA1ABC", 14025))  # confirmed slot: no highlight
    r = ctl.visible_rows()[0]
    assert r.hits == () and r.color is None and r.prefix == "JA" and r.lotw is not None


def test_challenge_spot_amber_and_pinned(ctl):
    ctl.on_spot(sp("JA1ABC", 21025))  # 15m not confirmed
    ctl.on_spot(sp("W1AW", 14025))
    rows = ctl.visible_rows()
    assert rows[0].spot.dx_call == "JA1ABC" and rows[0].color == ORANGE_400 and rows[0].bold
    assert rows[1].spot.dx_call == "W1AW"


def test_watch_beats_challenge_and_ignores_band_filter(ctl):
    ctl.bands = {"20m"}
    ctl.on_spot(sp("3W9A", 7025))
    r = ctl.visible_rows()[0]
    assert r.color == AMBER_200 and r.show_always and r.hits[0] == "watch"


def test_band_filter(ctl):
    ctl.on_spot(sp("W1AW", 7025))
    ctl.bands = {"20m"}
    assert ctl.visible_rows() == []


def test_matched_only_and_lotw_only(ctl):
    ctl.on_spot(sp("W1AW", 14025))
    ctl.on_spot(sp("JA1ABC", 14025))
    ctl.lotw_only = True
    assert [r.spot.dx_call for r in ctl.visible_rows()] == ["JA1ABC"]
    ctl.lotw_only = False
    ctl.matched_only = True
    assert ctl.visible_rows() == []  # both are confirmed slots: nothing matched


def test_pin_expires(ctl):
    ctl.on_spot(sp("JA1ABC", 21025))
    for i in range(5):
        ctl.on_spot(sp(f"W{i}AA", 14025))
    assert ctl.visible_rows()[0].spot.dx_call == "JA1ABC"
    ctl.clock.t += 16 * 60
    assert ctl.visible_rows()[0].spot.dx_call == "W4AA"  # back in time order


def test_newer_spot_replaces_pinned(ctl):
    ctl.on_spot(sp("JA1ABC", 21025))
    ctl.on_spot(sp("JA1ABC", 21030))
    assert len(ctl.pinned) == 1 and ctl.pinned[0].spot.freq_khz == 21030


def test_voice_alert_and_cooldown(ctl):
    alerts = ctl.on_spot(sp("RI1FJL", 14025))
    assert any(a.trigger.id == "voice" for a in alerts)
    assert not any(a.trigger.id == "voice" for a in ctl.on_spot(sp("RI1FJL", 14026)))


def test_toggle_trigger_restyles(ctl):
    ctl.on_spot(sp("JA1ABC", 21025))
    ctl.set_trigger_enabled("challenge", False)
    assert ctl.visible_rows()[0].color is None and not ctl.pinned


def test_empty_watch_list_is_disabled(cty):
    c = Controller(starter_triggers(), cty)
    c.on_spot(sp("W1AW", 14025))
    assert "watch" not in c.visible_rows()[0].hits


def test_delete_and_rate(ctl):
    ctl.on_spot(sp("W1AW", 14025))
    ctl.on_spot(sp("K1AB", 14025))
    assert ctl.rate_per_min() == 2
    ctl.delete(ctl.visible_rows()[0].key)
    assert len(ctl.visible_rows()) == 1
    ctl.clock.t += 61
    assert ctl.rate_per_min() == 0


def test_search_and_reset(ctl):
    ctl.on_spot(sp("JA1ABC", 14025))
    ctl.on_spot(sp("W1AW", 14025))
    ctl.search = "ja"
    assert [r.spot.dx_call for r in ctl.visible_rows()] == ["JA1ABC"]
    ctl.search = "japan"  # country name works too
    assert len(ctl.visible_rows()) == 1
    ctl.bands = set()
    ctl.reset_filters()
    assert len(ctl.visible_rows()) == 2


def test_lotw_list_loaded_after_start_is_used(cty):
    users = LotwUsers()  # empty at start-up, filled later in the background
    c = Controller(starter_triggers(), cty, lotw_users=users)
    c.on_spot(sp("EY7BP", 7074))
    assert c.visible_rows()[0].lotw is None
    users.parse("CALL,DATE,TIME\nEY7BP,2026-11-30,00:00:00\n")
    c.restyle()
    assert c.visible_rows()[0].lotw == "active"


def test_bearing_and_distance(cty):
    c = Controller(starter_triggers(), cty, home_grid="EM50")
    s = sp("JA1ABC", 14025)
    s.dx_grid = "PM95"
    c.on_spot(s)
    r = c.visible_rows()[0]
    assert 318 < r.deg < 326 and 10500 < r.km < 11500  # EM50 -> Tokyo is about 322 degrees
    c.on_spot(sp("VP8LP", 14025))  # no grid: uses CTY.DAT position for the Falklands
    r = c.visible_rows()[0]
    assert r.deg is not None and 150 < r.deg < 190


def test_no_home_no_bearing(cty):
    c = Controller(starter_triggers(), cty)
    c.on_spot(sp("JA1ABC", 14025))
    assert c.visible_rows()[0].deg is None
    c.set_home_grid("XX99")  # bad grid: ignored, not a crash
    assert c.home is None


def test_spots_are_kept_for_keep_minutes(ctl):
    """Default 20 minutes; search and bands look through everything kept."""
    assert ctl.keep_s == 20 * 60
    ctl.on_spot(sp("W1AW", 14025))
    ctl.clock.t += 15 * 60
    ctl.on_spot(sp("K1ABC", 14030))
    ctl.search = "W1AW"
    assert [r.spot.dx_call for r in ctl.visible_rows()] == ["W1AW"]  # 15 minutes old: still there
    ctl.clock.t += 6 * 60
    assert ctl.visible_rows() == []  # 21 minutes old: gone
    ctl.search = ""
    assert [r.spot.dx_call for r in ctl.visible_rows()] == ["K1ABC"]
    ctl.set_keep_minutes(5)
    assert ctl.visible_rows() == []  # K1ABC is 6 minutes old


def test_recolouring_keeps_a_spots_age(ctl):
    ctl.on_spot(sp("W1AW", 14025))
    ctl.clock.t += 19 * 60
    ctl.restyle()  # e.g. after an alert is edited
    ctl.clock.t += 2 * 60
    assert ctl.visible_rows() == []  # 21 minutes old, not 2


def test_challenge_flags_60m_too(cty):
    """60m isn't an ARRL Challenge band, but a 60m slot is flagged amber too."""
    from app.starter_triggers import apply_switches
    lb = Logbook()
    lb.add_qso(dxcc=339, band="20m", mode_group="CW", confirmed=True)
    c = Controller(starter_triggers(), cty, NeedsProvider(lb), LotwUsers(), clock=Clock())
    c.on_spot(sp("JA1ABC", 5357, "CW 10 dB"))  # CW is confirmed, so no ATNO MODE
    r = c.visible_rows()[0]
    assert r.spot.band == "60m" and "challenge" in r.hits and r.color == ORANGE_400

    # an older alerts file still has the 60m exclusion: it's taken out on start
    old = [t for t in starter_triggers()]
    old = [t if t.id != "challenge" else type(t)(id=t.id, name=t.name, conditions={
        "needs": {"any": ["new_band_dxcc"]}, "band": {"none": ["60m"]}}, actions=list(t.actions)) for t in old]
    fixed = next(t for t in apply_switches(old, True, True) if t.id == "challenge")
    assert "band" not in fixed.conditions


def test_highlights_stay_pinned_as_long_as_spots_are_kept(cty):
    lb = Logbook()
    lb.add_qso(dxcc=339, band="20m", mode_group="CW", confirmed=True)
    clock = Clock()
    c = Controller(starter_triggers(), cty, NeedsProvider(lb), LotwUsers(), clock=clock)  # default 20 minutes
    c.on_spot(sp("JA1ABC", 7025, "CW"))  # a Challenge slot: highlighted
    clock.t += 18 * 60
    c.visible_rows()
    assert [r.spot.dx_call for r in c.pinned] == ["JA1ABC"]  # still pinned at 18 minutes (was 15)
    c.set_keep_minutes(10)
    c.visible_rows()
    assert c.pinned == []  # pin time follows the keep time


def _sp_by(call, freq, spotter):
    return Spot(dx_call=call, freq_khz=freq, spotter=spotter, comment="CW 10 dB")


def test_pinned_line_keeps_a_spot_heard_on_your_continent(ctl):
    ctl.set_my_call("N4LR-22")
    assert ctl.my_cont == "NA"
    ctl.on_spot(_sp_by("JA1ABC", 21025, "W3LPL-#"))  # heard in North America
    ctl.on_spot(_sp_by("JA1ABC", 21026, "DL1ABC-#"))  # a newer one heard in Europe
    assert [r.spot.spotter for r in ctl.pinned] == ["W3LPL"]  # the NA spot stays on top, time unchanged
    assert ctl.rows[0].spot.spotter == "DL1ABC"  # the EU spot is still in the list
    ctl.on_spot(_sp_by("JA1ABC", 21027, "K1TTT-#"))  # a newer NA one does replace it
    assert [r.spot.freq_khz for r in ctl.pinned] == [21027]


def test_pinned_line_newest_when_far_or_continent_unknown(ctl):
    ctl.on_spot(_sp_by("JA1ABC", 21025, "W3LPL-#"))
    ctl.on_spot(_sp_by("JA1ABC", 21026, "DL1ABC-#"))
    assert ctl.pinned[0].spot.freq_khz == 21026  # no call set: the newest, as before
    ctl.set_my_call("DL1XX")  # in Europe, a European spot of course replaces a US one
    ctl.on_spot(_sp_by("JA1ABC", 21027, "W3LPL-#"))
    assert ctl.pinned[0].spot.freq_khz == 21026
