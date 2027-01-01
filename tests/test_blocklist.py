from app.blocklist import BlockList, normalise
from app.controller import Controller
from app.starter_triggers import starter_triggers
from engine import Spot


def sp(call, spotter="W3LPL", node=None, freq=14025):
    return Spot(dx_call=call, freq_khz=freq, spotter=spotter, node=node)


def test_dx_calls_with_portable_and_wildcards():
    bl = BlockList(calls=["D2UY", "*PIRATE"])
    assert bl.reason(sp("D2UY")) == "DX call"
    assert bl.blocks(sp("D2UY/P")) and bl.blocks(sp("EA8/D2UY"))
    assert bl.blocks(sp("XYPIRATE"))
    assert not bl.blocks(sp("D2UZ"))


def test_spotters_ignore_ssid_and_rbn_marker():
    bl = BlockList(spotters=["W3LPL", "DL8*"])
    assert bl.reason(sp("K1A", spotter="W3LPL-#")) == "spotter"  # skimmer
    assert bl.blocks(sp("K1A", spotter="W3LPL-2"))
    assert bl.blocks(sp("K1A", spotter="DL8LAS"))
    assert not bl.blocks(sp("K1A", spotter="W3LP"))


def test_nodes():
    bl = BlockList(nodes=["XX9JUNK-1"])
    assert bl.reason(sp("K1A", node="XX9JUNK-1")) == "node"
    assert not bl.blocks(sp("K1A", node="N4ZKF-1"))
    assert not bl.blocks(sp("K1A"))  # spots without a node (old "DX de" lines)


def test_add_remove_normalise_and_round_trip():
    bl = BlockList()
    assert bl.add("calls", " d2uy ") and not bl.add("calls", "D2UY")  # no repeats
    assert not bl.add("calls", "D2 UY") and normalise("bad call") is None
    bl.add("spotters", "w3lpl")
    assert bl.blocks(sp("D2UY"))
    back = BlockList.from_dict(bl.to_dict())
    assert back.to_dict() == {"calls": ["D2UY"], "spotters": ["W3LPL"], "nodes": [], "words": [], "beacons": False}
    back.remove("calls", "D2UY")
    assert not back.blocks(sp("D2UY", spotter="K3LR"))


def test_blocked_spots_never_reach_watch_or_alerts():
    ctl = Controller(starter_triggers(watch=["D2UY"], voice=["D2UY"]))
    ctl.set_blocklist(BlockList(calls=["D2UY"]))
    assert ctl.on_spot(sp("D2UY")) == ()  # no voice alert
    assert ctl.visible_rows() == [] and ctl.blocked_count == 1
    ctl.on_spot(sp("K1A"))
    assert [r.spot.dx_call for r in ctl.visible_rows()] == ["K1A"]


def test_blocking_removes_spots_already_shown():
    ctl = Controller(starter_triggers(watch=["D2UY"]))
    ctl.on_spot(sp("D2UY"))
    ctl.on_spot(sp("K1A", spotter="BADSKIM"))
    ctl.on_spot(sp("K2B"))
    ctl.set_blocklist(BlockList(calls=["D2UY"], spotters=["BADSKIM"]))
    assert [r.spot.dx_call for r in ctl.visible_rows()] == ["K2B"]


def test_comment_words():
    from engine import Spot
    bl = BlockList()
    assert bl.add("words", "  Idiot* ") and bl.words == ["idiot*"]
    assert bl.add("words", "go away")
    assert not bl.add("words", "IDIOT*")  # already there
    assert not bl.add("words", " -- ")  # no letters
    sp = lambda c: Spot(dx_call="K1ABC", freq_khz=14025, spotter="W1AW", comment=c)
    assert bl.reason(sp("you IDIOTS")) == "comment"
    assert bl.reason(sp("please GO   away now")) == "comment"
    assert bl.reason(sp("CQ idiotically")) == "comment"  # * = any letters
    assert bl.reason(sp("CW 22 dB 28 WPM CQ")) is None
    assert bl.reason(sp("goaway")) is None  # whole words only
    assert BlockList.from_dict(bl.to_dict()).words == ["go away", "idiot*"]


def test_blocking_a_skimmer_with_its_rbn_marker():
    bl = BlockList(spotters=["VU2OY-#"])
    skimmer = sp("JA1ABC", spotter="VU2OY-#")  # the "-#" is taken off and the spot marked RBN
    assert skimmer.spotter == "VU2OY" and skimmer.source == "rbn"
    assert bl.reason(skimmer) == "spotter"
    assert not bl.blocks(sp("JA1ABC", spotter="VU2OY"))  # his own (human) spots still show
    assert BlockList(spotters=["VU2OY"]).blocks(skimmer)  # without -#: both
    assert BlockList(spotters=["VU2*-#"]).blocks(skimmer)  # wildcards too


def test_ncdxf_beacons():
    from engine import Spot
    from app.blocklist import BEACON_CALLS, BlockList, is_ncdxf_beacon

    assert len(BEACON_CALLS) == 18 and {"4U1UN", "KH6RS", "CS3B", "ZS6DN", "LU4AA", "YV5B"} <= BEACON_CALLS

    def sp(call, freq):
        return Spot(dx_call=call, freq_khz=freq, spotter="K3FEF-#", comment="CW 11 dB 19 WPM NCDXF BCN")

    assert is_ncdxf_beacon(sp("CS3B", 18110.0)) and is_ncdxf_beacon(sp("KH6RS", 18110.9))
    assert is_ncdxf_beacon(sp("ZS6DN", 14100.1)) and is_ncdxf_beacon(sp("4U1UN", 28200))
    assert not is_ncdxf_beacon(sp("KH6RS", 14025))  # working people: not the beacon
    assert not is_ncdxf_beacon(sp("K1ABC", 18110))
    bl = BlockList()
    assert not bl.blocks(sp("CS3B", 18110))  # off until turned on
    bl.beacons = True
    assert bl.reason(sp("CS3B", 18110)) == "NCDXF beacon" and not bl.blocks(sp("CS3B", 7025))
    again = BlockList.from_dict(bl.to_dict())
    assert again.beacons and again.blocks(sp("LU4AA", 21150))
