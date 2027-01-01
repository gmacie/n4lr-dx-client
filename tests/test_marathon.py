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


def test_marathon_challenge_by_band(zones):
    from datetime import date

    lb = Logbook()
    lb.add_qso(dxcc=291, band="20m", mode_group="CW", qso_date=date(2027, 1, 2), cq_zone=5)
    lb.add_qso(dxcc=291, band="40m", mode_group="PHONE", qso_date=date(2027, 1, 3), cq_zone=5)
    lb.add_qso(dxcc=339, band="20m", mode_group="DIGI", qso_date=date(2027, 1, 4), cq_zone=25)
    lb.add_qso(dxcc=339, band="160m", mode_group="CW", qso_date=date(2027, 1, 5), cq_zone=25)  # not a Challenge band
    lb.add_qso(dxcc=339, band="6m", mode_group="CW", qso_date=date(2027, 1, 5), cq_zone=25)
    ch = lb.marathon_challenge(2027)
    assert ch["bands"]["20m"] == {"countries": 2, "zones": 2} and ch["bands"]["40m"] == {"countries": 1, "zones": 1}
    assert ch["score"] == 6 and lb.marathon(2027)["score"] == 4  # the Marathon counts each once
    lb2 = Logbook.from_dict(lb.to_dict())
    assert lb2.marathon_challenge(2027) == ch and lb2.marathon_version == 2


def test_marathon_from_saved_files_once():
    lb = Logbook()
    lb.marathon_version = 0
    text = ("<EOH><CALL:4>W1AW<BAND:3>20M<MODE:2>CW<QSO_DATE:8>20270102<DXCC:3>291<CQZ:1>5<EOR>"
            "<CALL:4>W1AW<BAND:4>160M<MODE:2>CW<QSO_DATE:8>20270102<DXCC:3>291<CQZ:1>5<EOR>")
    assert lb.add_lotw_marathon(text) == 2 and lb.marathon_version == 2
    assert lb.marathon_challenge(2027)["bands"]["20m"] == {"countries": 1, "zones": 1}
    assert lb.marathon_challenge(2027)["score"] == 2 and 291 in lb.marathon_dxcc[2027]


def test_marathon_needs_by_band(zones):
    from datetime import date, datetime, timezone

    from engine import needs as N
    from engine.spot import Spot
    from engine.status import NeedsProvider

    lb = Logbook()
    lb.add_qso(dxcc=291, band="20m", mode_group="CW", qso_date=date(2027, 1, 2), cq_zone=5)
    needs = NeedsProvider(lb)

    def sp(band, dxcc=291, cq=5):
        return Spot(dx_call="W1XX", freq_khz=14025, spotter="K1TTT", band=band, dx_dxcc=dxcc, dx_cq=cq,
                    time=datetime(2027, 1, 9, tzinfo=timezone.utc))
    assert not {N.NEW_MARATHON_DXCC, N.NEW_MARATHON_BAND_DXCC, N.NEW_MARATHON_BAND_ZONE} & needs(sp("20m"))
    assert {N.NEW_MARATHON_BAND_DXCC, N.NEW_MARATHON_BAND_ZONE} <= needs(sp("40m"))
    assert N.NEW_MARATHON_DXCC not in needs(sp("40m"))  # worked this year on 20m
    assert not {N.NEW_MARATHON_BAND_DXCC} & needs(sp("160m"))  # 160 isn't a Challenge band
    assert not {N.NEW_MARATHON_DXCC, N.NEW_MARATHON_ZONE} & needs(sp("2m", dxcc=339, cq=25))  # 2m doesn't count
