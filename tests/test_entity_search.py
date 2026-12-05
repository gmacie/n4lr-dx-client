from app import entity_search as S
from engine.dxcc import default_list

ITEMS = S.build(default_list().current())


def labels(q, **kw):
    return [i.label for i in S.search(ITEMS, q, **kw)]


def names(q, **kw):
    return [i.name for i in S.search(ITEMS, q, **kw)]


def test_by_prefix():
    assert names("5H") == ["Tanzania"]
    assert names("vp8")[0] == "Falkland Is." and len(names("vp8")) == 5
    assert names("VE3") == ["Canada"]  # inside the VA-VG range
    assert names("EA8")[0] == "Canary Is."
    assert names("3B7") == ["Agalega & St. Brandon Is."]  # "3B6,7"


def test_by_country_name_part():
    assert names("falk") == ["Falkland Is."]  # not France (prefix F)
    assert "Italy" not in names("isl")
    assert set(names("afr")) == {"Central Africa", "South Africa"}
    assert "Guantanamo Bay" in names("guan")


def test_full_callsign_through_cty_lookup():
    falk = next(i.code for i in ITEMS if i.name == "Falkland Is.")
    assert names("VP8PJ", lookup=lambda c: falk)[0] == "Falkland Is."


def test_empty_and_limit():
    assert S.search(ITEMS, "  ") == []
    assert len(S.search(ITEMS, "K", limit=3)) == 3
