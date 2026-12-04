import json
from pathlib import Path

import pytest

from engine import (
    FilterEngine,
    Spot,
    Trigger,
    TriggerError,
    band_for,
    enrich_basic,
    guess_mode,
    load_triggers,
    save_triggers,
)
from engine import needs

ROOT = Path(__file__).resolve().parents[1]


def spot(call="JA1ABC", freq=18080.0, spotter="W3LPL-#", comment="CW 18 dB 28 WPM CQ", source="rbn", **kw):
    s = Spot(dx_call=call, freq_khz=freq, spotter=spotter, comment=comment, source=source)
    enrich_basic(s)
    defaults = dict(dx_dxcc=339, dx_cont="AS", dx_cq=25, spotter_dxcc=291, spotter_cont="NA", spotter_cq=5)
    defaults.update(kw)
    for k, v in defaults.items():
        setattr(s, k, v)
    return s


def trig(conditions, **kw):
    return Trigger(id=kw.pop("id", "t"), name="t", conditions=conditions, **kw)


# ------------------------------------------------------------ band plan


@pytest.mark.parametrize(
    "freq,band",
    [(1825, "160m"), (7000, "40m"), (7300, "40m"), (7301, None), (14074, "20m"), (50313, "6m"), (144174, "2m"), (9000, None)],
)
def test_band_for(freq, band):
    assert band_for(freq) == band


@pytest.mark.parametrize(
    "freq,comment,mode",
    [
        (14025, "CW 20 dB 30 WPM CQ", "CW"),
        (14080, "RTTY 12 dB 45 BPS", "RTTY"),
        (14075.2, "", "FT8"),
        (14081.0, "", "FT4"),
        (14025, "", "CW"),
        (14250, "", "SSB"),
        (14025, "up 2 usb", "SSB"),  # comment wins over band plan
        (5357, "", "FT8"),
        (5400, "", None),  # 60m: no guess
    ],
)
def test_guess_mode(freq, comment, mode):
    assert guess_mode(freq, comment) == mode


def test_enrich_sets_group():
    s = spot(freq=14074.5, comment="")
    assert (s.band, s.mode, s.mode_group) == ("20m", "FT8", "DIGI")
    s = spot(freq=14200, comment="")
    assert s.mode_group == "PHONE"


def test_spot_normalises():
    s = Spot(dx_call=" ja1abc ", freq_khz=14025, spotter="k1ttt-#", source="RBN")
    assert (s.dx_call, s.spotter, s.source) == ("JA1ABC", "K1TTT", "rbn")


# ------------------------------------------------------------ conditions


def test_or_within_field_and_across_fields():
    t = trig({"band": {"any": ["17m", "12m"]}, "dx_cont": {"any": ["AS"]}})
    assert t.matches(spot(freq=18080))
    assert t.matches(spot(freq=24900))
    assert not t.matches(spot(freq=14025))  # wrong band
    assert not t.matches(spot(freq=18080, dx_cont="EU"))  # wrong continent


def test_none_excludes():
    t = trig({"mode_group": {"none": ["DIGI"]}})
    assert t.matches(spot(comment="CW 10 dB"))
    assert not t.matches(spot(freq=18100.5, comment="FT8 -10 dB"))


def test_any_and_none_together():
    t = trig({"dx_call": {"any": ["JA*"], "none": ["JA1ABC"]}})
    assert t.matches(spot(call="JA7XYZ"))
    assert not t.matches(spot(call="JA1ABC"))


def test_empty_lists_mean_no_restriction():
    t = trig({"band": {"any": []}, "mode": {}})
    assert t.matches(spot())


def test_unknown_value_any_fails_none_passes():
    s = spot(dx_cont=None)
    assert not trig({"dx_cont": {"any": ["AS"]}}).matches(s)
    assert trig({"dx_cont": {"none": ["EU"]}}).matches(s)


def test_callsign_wildcards():
    t = trig({"dx_call": {"any": ["VP8*", "3Y?", "[JK]A1*"]}})
    for c in ("VP8PJ", "3Y0", "KA1ZZ", "JA1ABC"):
        assert t.matches(spot(call=c)), c
    for c in ("VP2V", "3Y0J", "JA2ABC", "W1AW"):
        assert not t.matches(spot(call=c)), c


def test_callsign_pattern_case_insensitive():
    assert trig({"dx_call": {"any": ["vp8*"]}}).matches(spot(call="VP8PJ"))


def test_spotter_pattern_strips_rbn_suffix():
    assert trig({"spotter": {"any": ["W3LPL"]}}).matches(spot(spotter="W3LPL-#"))


def test_int_fields():
    t = trig({"dx_dxcc": {"any": [339, "318"]}, "dx_cq": {"none": [24]}})
    assert t.matches(spot())
    assert not t.matches(spot(dx_cq=24))


def test_freq_ranges():
    t = trig({"freq_khz": {"any": [[14000, 14060], [7000, 7040]]}})
    assert t.matches(spot(freq=14025))
    assert t.matches(spot(freq=7040))
    assert not t.matches(spot(freq=14080))


def test_comment_regex():
    t = trig({"comment": {"any": [r"\bup\b", "QSX"], "none": ["pirate"]}})
    assert t.matches(spot(comment="CW up 2"))
    assert t.matches(spot(comment="qsx 14030"))
    assert not t.matches(spot(comment="up 1 pirate!"))
    assert not t.matches(spot(comment="CW 20 dB"))


def test_needs_tags():
    t = trig({"needs": {"any": [needs.NEW_GRID, needs.NEW_BAND_GRID]}})
    assert t.matches(spot(needs=frozenset({needs.NEW_BAND_GRID})))
    assert not t.matches(spot(needs=frozenset({needs.NEW_DXCC})))
    assert not t.matches(spot())
    t2 = trig({"needs": {"none": [needs.UNCONFIRMED_DXCC]}})
    assert t2.matches(spot())


def test_grid_pattern():
    t = trig({"band": {"any": ["6m"]}, "dx_grid": {"any": ["FN*", "EN9?"]}})
    assert t.matches(spot(freq=50313, comment="", dx_grid="fn42"))
    assert t.matches(spot(freq=50313, comment="", dx_grid="EN91"))
    assert not t.matches(spot(freq=50313, comment="", dx_grid="EM73"))
    assert not t.matches(spot(freq=50313, comment="", dx_grid=None))


def test_source_field():
    t = trig({"source": {"none": ["RBN"]}})
    assert not t.matches(spot(source="rbn"))
    assert t.matches(spot(source="cluster"))


def test_disabled_trigger_never_matches():
    assert not trig({}, enabled=False).matches(spot())


def test_no_conditions_matches_everything():
    assert trig({}).matches(spot())


# ------------------------------------------------------------ validation


@pytest.mark.parametrize(
    "conditions",
    [
        {"colour": {"any": ["red"]}},  # unknown field
        {"band": ["20m"]},  # not {any/none}
        {"band": {"some": ["20m"]}},  # unknown key
        {"band": {"any": "20m"}},  # not a list
        {"dx_dxcc": {"any": ["Japan"]}},  # not a number
        {"freq_khz": {"any": [[14100, 14000]]}},  # low > high
        {"freq_khz": {"any": [14000]}},  # not a pair
        {"comment": {"any": ["(unclosed"]}},  # bad regex
        {"dx_call": {"any": [""]}},  # empty pattern
    ],
)
def test_bad_conditions_rejected(conditions):
    with pytest.raises(TriggerError):
        trig(conditions)


def test_bad_trigger_shape_rejected():
    with pytest.raises(TriggerError):
        Trigger.from_dict({"id": "x", "conditons": {}})  # typo
    with pytest.raises(TriggerError):
        Trigger.from_dict({"name": "no id"})
    with pytest.raises(TriggerError):
        trig({}, cooldown_key=("comment",))
    with pytest.raises(TriggerError):
        trig({}, cooldown_min=-1)


def test_duplicate_ids_rejected():
    with pytest.raises(TriggerError):
        FilterEngine([trig({}, id="a"), trig({}, id="a")])


# ------------------------------------------------------------ engine + cooldown


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_cooldown_suppresses_alert_but_not_hit():
    clock = FakeClock()
    eng = FilterEngine([trig({"dx_cont": {"any": ["AS"]}}, cooldown_min=10)], clock=clock)

    r1 = eng.process(spot())
    assert len(r1.hits) == 1 and len(r1.alerts) == 1

    clock.t += 60  # 1 minute later, another skimmer
    r2 = eng.process(spot(spotter="K1TTT-#"))
    assert len(r2.hits) == 1  # row still highlighted
    assert len(r2.alerts) == 0  # but no second voice alert

    clock.t += 10 * 60  # past cooldown
    assert len(eng.process(spot()).alerts) == 1


def test_cooldown_is_per_call_band_mode():
    clock = FakeClock()
    eng = FilterEngine([trig({}, cooldown_min=10)], clock=clock)
    assert eng.process(spot(freq=18080)).alerts
    assert eng.process(spot(freq=24900)).alerts  # new band -> alerts
    assert eng.process(spot(call="JA2XYZ")).alerts  # new call -> alerts
    assert not eng.process(spot(freq=18081)).alerts  # same call/band/mode


def test_custom_cooldown_key():
    clock = FakeClock()
    eng = FilterEngine([trig({}, cooldown_min=10, cooldown_key=("dx_dxcc",))], clock=clock)
    assert eng.process(spot(call="JA1ABC")).alerts
    assert not eng.process(spot(call="JA2XYZ", freq=24900)).alerts  # same entity


def test_zero_cooldown_always_alerts():
    eng = FilterEngine([trig({})])
    assert eng.process(spot()).alerts
    assert eng.process(spot()).alerts


def test_reload_keeps_cooldown_for_surviving_ids():
    clock = FakeClock()
    a = trig({}, id="a", cooldown_min=10)
    eng = FilterEngine([a], clock=clock)
    eng.process(spot())
    eng.load([a, trig({}, id="b", cooldown_min=10)])
    r = eng.process(spot())
    assert [x.trigger.id for x in r.alerts] == ["b"]


def test_multiple_triggers_each_report():
    eng = FilterEngine([trig({"band": {"any": ["17m"]}}, id="a"), trig({"dx_cont": {"any": ["EU"]}}, id="b"), trig({}, id="c")])
    assert [t.id for t in eng.process(spot()).hits] == ["a", "c"]


def test_prune_drops_old_entries():
    clock = FakeClock()
    eng = FilterEngine([trig({}, cooldown_min=1)], clock=clock)
    eng.PRUNE_EVERY = 5
    for i in range(3):
        eng.process(spot(call=f"JA{i}AA"))
    clock.t += 3600
    for _ in range(5):
        eng.process(spot(call="W1AW"))
    assert all(k[1] == "W1AW" for k in eng._last_fired)


# ------------------------------------------------------------ files


def test_round_trip(tmp_path):
    ts = [
        trig({"band": {"any": ["20m"]}}, id="a", actions=[{"type": "voice"}], cooldown_min=5),
        trig({}, id="b", cooldown_key=("dx_dxcc",)),
    ]
    p = tmp_path / "t.json"
    save_triggers(p, ts)
    back = load_triggers(p)
    assert [t.to_dict() for t in back] == [t.to_dict() for t in ts]


def test_example_file_loads():
    ts = load_triggers(ROOT / "triggers.example.json")
    assert ts and all(isinstance(t, Trigger) for t in ts)
    FilterEngine(ts)


# ------------------------------------------------------------ watch-list condition


def test_watch_list_per_call_bands():
    t = trig({"watch_list": {"any": [{"call": "3W9A"}, {"call": "VP8*", "bands": ["20m", "17M"]}]}})
    assert t.matches(spot(call="3W9A", freq=7025))  # no bands = all bands
    assert t.matches(spot(call="3W9A", freq=50313, comment=""))
    assert t.matches(spot(call="VP8PJ", freq=14025))
    assert t.matches(spot(call="VP8PJ", freq=18080))
    assert not t.matches(spot(call="VP8PJ", freq=7025))  # not on 40m
    assert not t.matches(spot(call="W1AW", freq=14025))


def test_watch_list_round_trip_and_empty():
    t = trig({"watch_list": {"any": [{"call": "KZ5DX", "bands": ["6m"]}]}})
    assert Trigger.from_dict(t.to_dict()).matches(spot(call="KZ5DX", freq=50313, comment=""))
    # an empty call list matches nothing (never "every call", unlike other fields)
    assert not trig({"watch_list": {"any": []}}).matches(spot())


@pytest.mark.parametrize("bad", [
    {"watch_list": {"any": ["3W9A"]}},  # entry must be an object
    {"watch_list": {"any": [{"call": ""}]}},
    {"watch_list": {"any": [{"call": "3W9A", "bands": "20m"}]}},
    {"watch_list": {"any": [{"call": "3W9A", "colour": "red"}]}},
    {"watch_list": {"some": []}},
])
def test_watch_list_rejects_bad_entries(bad):
    with pytest.raises(TriggerError):
        trig(bad)
