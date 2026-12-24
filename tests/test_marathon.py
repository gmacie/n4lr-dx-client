import pytest

from engine import logbook as L
from engine.logbook import Logbook


def adif(*recs):
    def rec(d):
        return " ".join(f"<{k}:{len(v)}>{v}" for k, v in d.items()) + " <EOR>"
    return "<EOH>\n" + "\n".join(rec(d) for d in recs)


def q(call, dxcc, date, cqz="", confirmed=False, band="20m"):
    r = {"CALL": call, "BAND": band, "MODE": "CW", "QSO_DATE": date, "DXCC": str(dxcc)}
    if cqz:
        r["CQZ"] = cqz
    if confirmed:
        r["QSL_RCVD"] = "Y"
    return r


@pytest.fixture
def zones(monkeypatch):
    table = {"K1ABC": 5, "W6XX": 3, "3Y0J": 38, "VP8PJ": 13}
    monkeypatch.setattr(L, "ZONE_OF", lambda call: table.get(call))


def test_marathon_counts_worked_by_year(zones):
    lb = Logbook()
    lb.add_lotw_adif(adif(
        q("K1ABC", 291, "20270105"),  # not confirmed: zone from CTY.DAT
        q("W6XX", 291, "20270203", band="40m"),  # same country, new zone
        q("3Y0J", 24, "20270310", cqz="38", confirmed=True),
        q("VP8PJ", 238, "20261230"),  # last year
    ))
    m = lb.marathon(2027)
    assert (m["countries"], m["zones"], m["score"]) == (2, [3, 5, 38], 5)
    assert lb.marathon(2026)["countries"] == 1 and lb.marathon(2026)["zones"] == [13]
    assert m["years"] == [2026, 2027]
    assert lb.marathon(2028)["score"] == 0


def test_qsl_zone_wins_over_cty(zones):
    lb = Logbook()
    lb.add_lotw_adif(adif(q("K1ABC", 291, "20270105", cqz="4", confirmed=True)))
    assert lb.marathon(2027)["zones"] == [4]


def test_no_zone_without_cty_or_cqz(monkeypatch):
    monkeypatch.setattr(L, "ZONE_OF", None)
    lb = Logbook()
    lb.add_lotw_adif(adif(q("K1ABC", 291, "20270105")))
    assert lb.marathon(2027) == {"countries": 1, "zones": [], "score": 1, "years": [2027]}


def test_deleted_entities_dont_count(zones):
    lb = Logbook()
    deleted = lb.dxcc_list.deleted()[0].code
    lb.add_lotw_adif(adif(q("XX1X", deleted, "20270105"), q("K1ABC", 291, "20270106")))
    assert lb.marathon(2027)["countries"] == 1


def test_adif_import_counts_too(monkeypatch):
    monkeypatch.setattr(L, "ZONE_OF", None)

    class Cty:
        def lookup(self, call):
            return type("Hit", (), {"cq": 14, "dxcc": 230})() if call.startswith("DL") else None

    lb = Logbook()
    lb.add_worked_adif(adif(q("DL1ABC", 230, "20270402"), q("3Y0J", 24, "20270403", cqz="38")), Cty())
    m = lb.marathon(2027)
    assert m["countries"] == 2 and m["zones"] == [14, 38]


def test_round_trip(zones):
    lb = Logbook()
    lb.add_lotw_adif(adif(q("K1ABC", 291, "20270105")))
    back = Logbook.from_dict(lb.to_dict())
    assert back.marathon(2027) == lb.marathon(2027)


def test_only_160_through_6_meters(zones):
    lb = Logbook()
    lb.add_lotw_adif(adif(q("K1ABC", 291, "20270105", band="2m"), q("3Y0J", 24, "20270106", cqz="38", band="6m"),
                          q("VP8PJ", 238, "20270107", band="160m")))
    m = lb.marathon(2027)
    assert m["countries"] == 2 and m["zones"] == [13, 38]  # the 2m QSO doesn't count
    lb2 = Logbook()
    lb2.add_worked_adif(adif(q("K1ABC", 291, "20270105", band="70cm")), None)
    assert lb2.marathon(2027)["countries"] == 0
