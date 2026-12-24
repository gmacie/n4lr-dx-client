from app.controller import Controller
from app.starter_triggers import starter_triggers
from app import watchlist as W
from engine import Spot, Trigger


def watch(ts):
    return next(t for t in ts if t.id == "watch")


def sp(call, freq):
    return Spot(dx_call=call, freq_khz=freq, spotter="W3LPL-#", comment="CW 10 dB")


def test_reads_old_style_trigger():
    old = Trigger(id="watch", name="Watch", conditions={"dx_call": {"any": ["3w9a", "KZ5DX"]}})
    assert W.entries_of(old) == [{"call": "3W9A", "bands": [], "history": False, "phone": False},
                                 {"call": "KZ5DX", "bands": [], "history": False, "phone": False}]
    new = W.with_entries(old, W.entries_of(old))
    assert "dx_call" not in new.conditions and new.conditions["watch_list"]["any"][0] == {"call": "3W9A"}


def test_add_remove_bands():
    e = W.add([], "VP8*", ["20m", "17m"])
    e = W.add(e, "3W9A", [])
    assert e == [{"call": "3W9A", "bands": []}, {"call": "VP8*", "bands": ["20m", "17m"]}]  # band-plan order
    e = W.add(e, "3W9A", ["6m"])  # re-adding replaces
    assert e[0] == {"call": "3W9A", "bands": ["6m"]}
    e = W.set_band(e, "VP8*", "20m", False)
    assert e[1]["bands"] == ["17m"]
    e = W.set_band(e, "VP8*", "17m", False)  # last band stays rather than becoming "all"
    assert e[1]["bands"] == ["17m"]
    e = W.set_band(e, "3W9A", "160m", True)
    assert e[0]["bands"] == ["160m", "6m"]
    assert W.remove(e, "3W9A") == [e[1]]


def test_all_bands_ticked_means_all():
    e = [{"call": "3W9A", "bands": [b for b in W.BANDS if b != "6m"]}]
    assert W.set_band(e, "3W9A", "6m", True) == [{"call": "3W9A", "bands": []}]


def test_empty_list_stays_on_but_matches_nothing():
    """The bug behind the whole screen turning purple: an emptied Voice list
    was switched off with no call list left, and switching it back on
    matched every spot."""
    t = watch(starter_triggers())
    assert t.enabled and t.conditions["watch_list"] == {"any": []}
    t = W.with_entries(W.with_entries(t, [{"call": "3W9A", "bands": []}]), [])
    assert t.enabled and t.conditions["watch_list"] == {"any": []}
    ctl = Controller([t])
    ctl.on_spot(sp("VP8PJ", 14025))
    assert ctl.visible_rows()[0].hits == ()


def test_apply_switches_repairs_old_files_and_hides_ffma_vucc():
    from app.starter_triggers import apply_switches
    old = starter_triggers()
    v = voice(old)
    v.conditions, v.enabled = {}, False  # how an emptied list used to be saved
    for t in old:
        if t.id == "challenge":
            t.enabled = False  # an old chip switched off
    out = {t.id: t for t in apply_switches(old, show_ffma=False, show_vucc=True)}
    assert out["voice"].enabled and out["voice"].conditions == {"watch_list": {"any": []}}
    assert out["challenge"].enabled and out["watch"].enabled
    assert not out["ffma"].enabled and out["vucc"].enabled
    ctl = Controller(list(out.values()))
    ctl.on_spot(sp("VP8PJ", 14025))
    assert "voice" not in ctl.visible_rows()[0].hits


def test_normalise_call():
    assert W.normalise_call(" vp8* ") == "VP8*"
    assert W.normalise_call("KH6/W1AW") == "KH6/W1AW"
    for bad in ("", "  ", "VP8 PJ", "W1AW;"):
        assert W.normalise_call(bad) is None


def test_controller_uses_edited_list():
    ctl = Controller(starter_triggers(watch=["3W9A"]))
    ctl.on_spot(sp("VP8PJ", 14025))
    assert "watch" not in ctl.visible_rows()[0].hits
    new = W.with_entries(watch(ctl.triggers), W.add(W.entries_of(watch(ctl.triggers)), "VP8*", ["20m"]))
    ctl.replace_trigger(new)
    assert "watch" in ctl.visible_rows()[0].hits  # existing row recoloured
    ctl.on_spot(sp("VP8PJ", 7025))
    assert "watch" not in ctl.visible_rows()[0].hits  # not on 40m
    assert [t.id for t in ctl.triggers][:2] == ["watch", "voice"]  # order kept


def voice(ts):
    return next(t for t in ts if t.id == "voice")


def test_unified_list_and_split():
    ts = starter_triggers(watch=["3W9A", "W5UE"], voice=["RI1FJL"])
    u = W.unified(watch(ts), voice(ts))
    assert u == [{"call": "3W9A", "bands": [], "history": False, "phone": False, "voice": False},
                 {"call": "RI1FJL", "bands": [], "history": False, "phone": False, "voice": True},
                 {"call": "W5UE", "bands": [], "history": False, "phone": False, "voice": False}]
    u = W.set_voice(u, "W5UE", True)
    u = W.set_band(u, "W5UE", "6m", False)
    assert u[2]["voice"] is True  # band change keeps the voice tick
    w, v = W.split(u)
    assert [e["call"] for e in w] == ["3W9A", "RI1FJL", "W5UE"]  # every call is watched
    assert [e["call"] for e in v] == ["RI1FJL", "W5UE"]  # these are spoken too
    assert "6m" not in v[1]["bands"] and "6m" not in w[2]["bands"]


def test_call_in_both_old_lists_counts_as_voice():
    ts = starter_triggers(watch=["RI1FJL"], voice=["RI1FJL"])
    assert W.unified(watch(ts), voice(ts)) == [{"call": "RI1FJL", "bands": [], "voice": True, "history": False,
                                                "phone": False}]


def test_voice_tick_adds_speech_but_keeps_the_red_highlight():
    ctl = Controller(starter_triggers(watch=["W5UE"]))
    ctl.on_spot(sp("W5UE", 14025))
    assert ctl.visible_rows()[0].hits == ("watch",)
    u = W.set_voice(W.unified(watch(ctl.triggers), voice(ctl.triggers)), "W5UE", True)
    w_e, v_e = W.split(u)
    ctl.replace_trigger(W.with_entries(watch(ctl.triggers), w_e))
    ctl.replace_trigger(W.with_entries(voice(ctl.triggers), v_e))
    r = ctl.visible_rows()[0]
    assert r.hits == ("watch", "voice") and r.color == "#FFE082"  # still yellow
    assert Controller.trigger_color(voice(ctl.triggers)) is None  # voice has no colour


def test_old_purple_voice_files_are_converted():
    from app.starter_triggers import apply_switches
    from engine import Trigger
    old_voice = Trigger(id="voice", name="Voice", conditions={"watch_list": {"any": [{"call": "RI1FJL"}]}},
                        actions=[{"type": "highlight", "color": "#AB47BC"}, {"type": "show_always"},
                                 {"type": "voice", "text": "{call} on {band}"}], cooldown_min=10)
    ts = [t if t.id != "voice" else old_voice for t in starter_triggers(watch=["3W9A"])]
    out = {t.id: t for t in apply_switches(ts, False, False)}
    assert out["voice"].actions == [{"type": "voice", "text": "{call} on {band}"}]
    assert [e["call"] for e in out["watch"].conditions["watch_list"]["any"]] == ["3W9A", "RI1FJL"]
    assert [(e["call"], e["voice"]) for e in W.unified(out["watch"], out["voice"])] == \
        [("3W9A", False), ("RI1FJL", True)]


def test_old_dx_call_format_from_early_betas_does_not_match_everything():
    """0.4-0.6 saved an empty Watch / Voice as dx_call: {any: []}, switched off.
    Switched on by 0.7.3+, that matched every spot (all red, every spot spoken)."""
    from app.starter_triggers import apply_switches
    from engine import Trigger
    old = [Trigger(id="watch", name="Watch", enabled=False, conditions={"dx_call": {"any": []}},
                   actions=[{"type": "highlight", "color": "#EF5350"}, {"type": "show_always"}]),
           Trigger(id="voice", name="Voice", enabled=False, conditions={"dx_call": {"any": ["ri1fjl"]}},
                   actions=[{"type": "highlight", "color": "#AB47BC"}, {"type": "show_always"},
                            {"type": "voice", "text": "{call} on {band}"}])]
    out = {t.id: t for t in apply_switches(old + starter_triggers()[2:], False, False)}
    assert out["watch"].conditions == {"watch_list": {"any": [{"call": "RI1FJL"}]}}
    assert out["voice"].conditions == {"watch_list": {"any": [{"call": "RI1FJL"}]}}
    ctl = Controller(list(out.values()))
    ctl.on_spot(sp("DL1ABC", 14025))
    assert ctl.visible_rows()[0].hits == ()
    ctl.on_spot(sp("RI1FJL", 14025))
    assert ctl.visible_rows()[0].hits == ("watch", "voice")


def test_several_calls_in_one_go():
    good, bad = W.split_calls(" vp8pj, 3y0j  k1abc;VP8PJ  bad!call ")
    assert good == ["VP8PJ", "3Y0J", "K1ABC"] and bad == ["bad!call"]
    assert W.split_calls("") == ([], [])



def test_phone_tick_is_kept_and_matched():
    from services import notify as N
    ts = starter_triggers(watch=["3Y0J", "VP8*"])
    u = W.set_phone(W.unified(watch(ts), voice(ts)), "VP8*", True)
    u = W.set_band(u, "VP8*", "6m", False)
    w, _ = W.split(u)
    t = W.with_entries(watch(ts), w)
    Controller(triggers=[t])  # still a valid trigger (phone isn't a match rule)
    assert W.entries_of(t)[1]["phone"] is True and W.entries_of(t)[0]["phone"] is False
    s20, s6, other = sp("VP8PJ", 14025.0), sp("VP8PJ", 50313.0), sp("3Y0J", 14025.0)
    for s in (s20, s6, other):
        s.band = "6m" if s.freq_khz > 50000 else "20m"
    assert N.wants(t, [], s20) and not N.wants(t, [], s6) and not N.wants(t, [], other)
    assert N.wants(t, ["watch"], other)  # Watch ticked in Settings: every call
    assert W.add_entry([], "K1ABC", [], False, phone=True)[0]["phone"] is True
