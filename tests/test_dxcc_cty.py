"""DXCC list + CTY.DAT lookup.

tests/data/cty_sample.dat is an older CTY.DAT kept only for tests. Use the
current file from country-files.com in the real app.
"""

from pathlib import Path

import pytest

from engine import CtyDat, Spot, default_list, enrich
from engine.cty import _effective_prefix_call, clean_call

DATA = Path(__file__).with_name("data")


@pytest.fixture(scope="module")
def cty():
    return CtyDat(DATA / "cty_sample.dat")


@pytest.fixture(scope="module")
def dx():
    return default_list()


# ------------------------------------------------------------ ARRL list


def test_arrl_counts(dx):
    assert len(dx.current()) == 340
    assert len(dx.deleted()) == 62


def test_arrl_spot_checks(dx):
    assert dx.name(339) == "Japan"
    assert dx.name(291) == "United States of America"
    assert dx.name(468) == "Kingdom of Eswatini"
    assert dx.is_current(522)  # Kosovo, newest entity
    assert not dx.is_current(23)  # Blenheim Reef, deleted
    assert not dx.is_current(None)


# ------------------------------------------------------------ CTY.DAT <-> DXCC


def test_every_cty_entity_is_mapped(cty):
    assert cty.unmapped == []


def test_cty_covers_exactly_the_340(cty, dx):
    assert cty.dxcc_codes() == {e.code for e in dx.current()}


def test_no_two_cty_entries_claim_same_entity(cty):
    codes = [e.dxcc for e in cty.entities if not e.wae_only]
    assert len(codes) == len(set(codes))


def test_wae_entries_are_not_dxcc(cty):
    wae = {e.name: e.dxcc for e in cty.entities if e.wae_only}
    assert wae == {
        "Vienna Intl Ctr": 206,  # Austria
        "Shetland Islands": 279,  # Scotland
        "African Italy": 248,  # Italy
        "Sicily": 248,  # Italy
        "Bear Island": 259,  # Svalbard
        "European Turkey": 390,  # Turkey
    }
    assert len(cty.entities) == 346  # 340 DXCC + 6 WAE-only


def test_mapping_continents_agree_with_arrl(cty, dx):
    # CTY.DAT has no "AN" continent and files Antarctica-area entities as SA.
    allowed = {13, 199}
    bad = [
        (e.name, e.cont, dx.get(e.dxcc).cont)
        for e in cty.entities
        if not e.wae_only and e.dxcc not in allowed and e.cont not in dx.get(e.dxcc).cont
    ]
    assert bad == []


# ------------------------------------------------------------ lookups


@pytest.mark.parametrize(
    "call,code",
    [
        ("JA1ABC", 339),
        ("W1AW", 291),
        ("N4LR", 291),
        ("VE3XYZ", 1),
        ("KH6ABC", 110),  # Hawaii
        ("KH6/W1AW", 110),
        ("W1AW/KH6", 110),
        ("DL1ABC/EA8", 29),  # Canary Is.
        ("W1AW/P", 291),
        ("W1AW/4", 291),
        ("4U1UN", 289),  # exact call: UN HQ
        ("4U1ITU", 117),  # exact call: ITU HQ
        ("IT9ABC", 248),  # Sicily -> Italy for DXCC
        ("VP8LP", 141),  # Falklands
        ("3Y0E", 24),  # Bouvet: exact call only. Plain 3Y is Antarctica in CTY.DAT
        ("3Y0X", 199),  # Peter 1: exact call only
        ("3Y5ABC", 13),  # plain 3Y prefix -> Antarctica
        ("W3LPL-#", 291),
        ("ve3abc-2", 1),
    ],
)
def test_lookup_dxcc(cty, call, code):
    r = cty.lookup(call)
    assert r is not None, call
    assert r.dxcc == code, (call, r.entity.name)


def test_wae_lookup_keeps_its_own_name(cty):
    r = cty.lookup("IT9ABC")
    assert r.entity.name == "Sicily" and r.entity.wae_only and r.dxcc == 248


def test_maritime_mobile_has_no_entity(cty):
    assert cty.lookup("W1AW/MM") is None
    assert cty.lookup("") is None


def test_zone_and_continent(cty):
    r = cty.lookup("JA1ABC")
    assert (r.cont, r.cq, r.itu) == ("AS", 25, 45)
    assert r.lon > 0  # east positive


def test_helpers():
    assert clean_call(" k1ttt-# ") == "K1TTT"
    assert _effective_prefix_call("W1AW/4") == "W4AW"
    assert _effective_prefix_call("VP2E/W1AW") == "VP2E"
    assert _effective_prefix_call("W1AW/QRP") == "W1AW"


# ------------------------------------------------------------ enrichment


def test_enrich_full_spot(cty):
    s = enrich(Spot(dx_call="JA1ABC", freq_khz=18080.1, spotter="W3LPL-#", comment="CW 18 dB 28 WPM CQ"), cty)
    assert s.source == "rbn"
    assert (s.band, s.mode, s.mode_group) == ("17m", "CW", "CW")
    assert (s.dx_dxcc, s.dx_cont, s.dx_cq) == (339, "AS", 25)
    assert (s.spotter, s.spotter_dxcc, s.spotter_cont) == ("W3LPL", 291, "NA")


def test_human_spot_source(cty):
    s = enrich(Spot(dx_call="VP8LP", freq_khz=14025, spotter="N4LR"), cty)
    assert s.source == "cluster"


def test_unknown_call_leaves_none(cty):
    s = enrich(Spot(dx_call="W1AW/MM", freq_khz=14025, spotter="N4LR"), cty)
    assert s.dx_dxcc is None and s.dx_cont is None
