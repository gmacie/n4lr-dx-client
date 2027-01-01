from app import alerts as A
from app.controller import Controller
from app.starter_triggers import starter_triggers
from engine import Spot, Trigger, enrich_basic


def sp(call, freq, spotter="W3LPL-#", comment="", **kw):
    s = Spot(dx_call=call, freq_khz=freq, spotter=spotter, comment=comment)
    enrich_basic(s)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def test_round_trip_keeps_every_field():
    f = A.AlertForm(name="VP8 on CW", calls=["VP8*"], not_calls=["D2UY"], not_prefixes=["EA8", "CT3"], entities=[240], dx_cont=["SA"], spotter_cont=["NA"],
                    bands=["20m", "17m"], modes=["CW", "Other digital"], needs=["new_band_dxcc"], source="rbn",
                    comment_words=["UP", "QSX"], color=A.PALETTE["Teal"], bold=True, show_always=False,
                    voice=True, voice_text="{call} {band}", repeat_min=5)
    t = f.to_trigger()
    assert t.id.startswith("user-")
    back = A.AlertForm.from_trigger(Trigger.from_dict(t.to_dict()))
    f.id = t.id
    assert back == f


def test_no_condition_is_refused():
    assert "Choose at least one condition" in " ".join(A.validate(A.AlertForm()))
    assert A.validate(A.AlertForm(bands=["6m"])) == []
    assert A.validate(A.AlertForm(calls=["VP8 PJ"]))


def test_conditions_match_as_expected():
    t = A.AlertForm(calls=["VP8*"], bands=["20m"], modes=["CW"], comment_words=["UP"]).to_trigger()
    assert t.matches(sp("VP8PJ", 14025, comment="CW 20 dB QSX UP 2"))
    assert not t.matches(sp("VP8PJ", 14025, comment="CW 20 dB"))  # no UP
    assert not t.matches(sp("VP8PJ", 14074, comment="FT8 UP"))  # mode
    assert not t.matches(sp("VP8PJ", 14025, comment="SUPER"))  # word, not inside a word
    phone = A.AlertForm(modes=["Phone"]).to_trigger()
    assert phone.matches(sp("K1A", 14250, comment="SSB"))


def test_order_puts_user_alerts_between_watch_voice_and_needs():
    u1 = A.AlertForm(name="a", bands=["6m"]).to_trigger()
    u2 = A.AlertForm(name="b", bands=["6m"]).to_trigger()
    ts = A.order([u1] + starter_triggers(watch=["K1A"]) + [u2])
    assert [t.id for t in ts] == ["atno", "atno_mode", "watch", "voice", u1.id, u2.id,
                                   "challenge", "was", "marathon", "marathon_challenge", "ffma", "vucc"]


def test_row_colour_priority_and_alert_names():
    user = A.AlertForm(name="Any 20m", bands=["20m"], color="#26A69A")
    ts = A.with_user_alerts(starter_triggers(watch=["K1A"]), [user])
    ctl = Controller(ts)
    ctl.on_spot(sp("K1A", 14025))
    r = ctl.visible_rows()[0]
    assert r.hits[0] == "watch" and r.color == "#FFE082"  # watch list wins (yellow)
    assert user.id in r.hits  # but the alert is still listed
    ctl.on_spot(sp("K2B", 14025))
    assert ctl.visible_rows()[0].color == "#26A69A"


def test_with_user_alerts_replaces_and_reorders():
    a = A.AlertForm(name="a", bands=["6m"])
    b = A.AlertForm(name="b", bands=["10m"])
    ts = A.with_user_alerts(starter_triggers(), [a, b])
    ts = A.with_user_alerts(ts, [b, a])  # moved up
    assert [t.name for t in ts if A.is_user(t)] == ["b", "a"]
    ts = A.with_user_alerts(ts, [a])  # deleted b
    assert [t.name for t in ts if A.is_user(t)] == ["a"]
    assert len(ts) == 11  # the built-ins (WAS since 0.9.32, Marathon 0.9.34) and one alarm


def test_split_words():
    assert A.split_words(" vp8*, 3y0j  ft8;") == ["VP8*", "3Y0J", "FT8"]


def test_africa_on_6m_example():
    """Gordy's HamAlert trigger: 6m, DX in Africa, spotter in NA, not D2UY,
    not 5H / CN / CT3 / EA8 (already worked)."""
    f = A.AlertForm(name="AF on 6", bands=["6m"], dx_cont=["AF"], spotter_cont=["NA"],
                    not_calls=["D2UY"], not_prefixes=["5H", "CN", "CT3", "EA8"])
    assert A.validate(f) == []
    t = f.to_trigger()

    def spot(call, cont="AF", sp_cont="NA", f=50313):
        return sp(call, f, dx_cont=cont, spotter_cont=sp_cont)

    assert t.matches(spot("ZS6WN"))
    assert t.matches(spot("D2AB"))
    for c in ("D2UY", "D2UY/P", "EA8/D2UY", "EA8ABC", "CN8KD", "5H3EE", "CT3MD", "DL1ABC/EA8"):
        assert not t.matches(spot(c)), c
    assert not t.matches(spot("ZS6WN", sp_cont="EU"))
    assert not t.matches(spot("ZS6WN", f=28074))
    assert "not D2UY" in f.summary() and "not 5H CN CT3 EA8" in f.summary()


def test_exclusions_alone_are_not_enough():
    assert A.validate(A.AlertForm(not_calls=["D2UY"]))  # would match nearly every spot
    assert A.validate(A.AlertForm(not_prefixes=["EA-8"]))


def test_time_window_including_across_midnight():
    from datetime import datetime, timezone

    def at(hh, mm):
        return sp("K1A", 14025, time=datetime(2026, 12, 6, hh, mm, tzinfo=timezone.utc))

    day = A.AlertForm(bands=["20m"], time_from="1300", time_to="1700").to_trigger()
    assert day.matches(at(13, 0)) and day.matches(at(16, 59)) and not day.matches(at(17, 30))
    night = A.AlertForm(bands=["20m"], time_from="2200", time_to="0600")
    t = night.to_trigger()
    assert t.matches(at(23, 15)) and t.matches(at(0, 5)) and t.matches(at(5, 59))
    assert not t.matches(at(6, 30)) and not t.matches(at(12, 0))
    back = A.AlertForm.from_trigger(t)
    assert (back.time_from, back.time_to) == ("2200", "0600")
    assert "2200-0600Z" in night.summary()


def test_time_window_checks():
    assert A.validate(A.AlertForm(bands=["6m"], time_from="2200"))  # To missing
    assert A.validate(A.AlertForm(bands=["6m"], time_from="2500", time_to="0100"))
    assert A.validate(A.AlertForm(bands=["6m"], time_from="0100", time_to="0100"))
    assert A.validate(A.AlertForm(bands=["6m"], time_from="0000", time_to="0630")) == []


def test_cq_zones():
    assert A.parse_zones("3, 4 14-16") == [3, 4, 14, 15, 16]
    assert A.parse_zones("") == []
    assert isinstance(A.parse_zones("41"), str) and isinstance(A.parse_zones("5-3"), str)
    assert isinstance(A.parse_zones("zone 3"), str)
    assert A.format_zones([3, 4, 14, 15, 16, 22]) == "3, 4, 14-16, 22"
    f = A.AlertForm(name="Zone 23/24 on 160", bands=["160m"], cq_zones=[23, 24])
    t = f.to_trigger()
    assert t.matches(sp("UA0XYZ", 1825, dx_cq=23))
    assert not t.matches(sp("DL1ABC", 1825, dx_cq=14))
    back = A.AlertForm.from_trigger(t)
    assert back.cq_zones == [23, 24] and "CQ 23, 24" in f.summary()
    assert A.validate(A.AlertForm(cq_zones=[5])) == []  # zones alone are a condition
    assert A.validate(A.AlertForm(cq_zones=[45]))


def test_dx_grid_squares():
    f = A.AlertForm(name="EM grid", bands=["6m"], grids=["EM50", "FN"])
    assert A.validate(f) == []
    t = f.to_trigger()
    assert t.matches(sp("W4ABC", 50313, dx_grid="EM50"))
    assert t.matches(sp("W4ABC", 50313, dx_grid="EM50AB"))
    assert t.matches(sp("W1ABC", 50313, dx_grid="FN31"))
    assert not t.matches(sp("W5ABC", 50313, dx_grid="EM12"))
    assert not t.matches(sp("W5ABC", 50313))  # spot with no grid
    back = A.AlertForm.from_trigger(t)
    assert back.grids == ["EM50", "FN"] and "grid EM50 FN" in f.summary()
    assert A.validate(A.AlertForm(grids=["XX99"]))  # not a grid
    assert A.validate(A.AlertForm(grids=["IO9?"])) == []


def test_2m_is_an_available_band():
    from app import watchlist
    from app.controller import ALL_BANDS
    from engine.bandplan import band_for
    assert band_for(144174) == "2m"
    assert ALL_BANDS[-1] == watchlist.BANDS[-1] == A.BANDS[-1] == "2m"


def test_4m_is_an_available_band():
    from app import watchlist
    from app.controller import ALL_BANDS
    from engine.bandplan import band_for, guess_mode
    assert band_for(70154) == "4m"
    assert guess_mode(70155, "") == "FT8"
    assert ALL_BANDS[-2] == watchlist.BANDS[-2] == A.BANDS[-2] == "4m"
