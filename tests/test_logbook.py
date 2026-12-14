from datetime import datetime, timezone
from pathlib import Path

import pytest

from engine import Account, CtyDat, Logbook, NeedsProvider, Spot, enrich, ffma_grids, parse_adif
from engine import needs as N

DATA = Path(__file__).with_name("data")

# A small LoTW-style report. Lengths must be right: the parser trusts them.
def rec(**f):
    return "".join(f"<{k}:{len(v)}>{v}" for k, v in f.items()) + "<eor>\n"


LOTW = (
    "ARRL Logbook of the World Status Report\n<PROGRAMID:4>LoTW\n"
    "<APP_LoTW_LASTQSL:19>2026-08-15 21:30:28\n<eoh>\n"
    + rec(CALL="JA1ABC", BAND="20M", MODE="CW", APP_LOTW_MODEGROUP="CW", DXCC="339", QSO_DATE="20260105",
          QSL_RCVD="Y", CQZ="25")
    + rec(CALL="DL1XX", BAND="40M", MODE="FT8", APP_LOTW_MODEGROUP="DATA", DXCC="230", QSO_DATE="20250610",
          QSL_RCVD="N", CQZ="14")
    + rec(CALL="W5XYZ", BAND="6M", MODE="FT8", DXCC="291", QSO_DATE="20260701", QSL_RCVD="Y",
          GRIDSQUARE="EM12ab", MY_GRIDSQUARE="EM50xx")
    + rec(CALL="N7R", BAND="6M", MODE="FT8", DXCC="291", QSO_DATE="20260702", QSL_RCVD="Y",
          VUCC_GRIDS="DM79,DN70", MY_GRIDSQUARE="EM50")
    + rec(CALL="K1AWAY", BAND="6M", MODE="FT8", DXCC="291", QSO_DATE="20260703", QSL_RCVD="Y",
          GRIDSQUARE="FN42", MY_GRIDSQUARE="EM73")  # worked from another grid
    + rec(CALL="W1AW/MM", BAND="20M", MODE="SSB", DXCC="0", QSO_DATE="20260101", QSL_RCVD="Y")
    + rec(CALL="ZS9X", BAND="20M", MODE="SSB", DXCC="488", QSO_DATE="19900101", QSL_RCVD="Y")  # Walvis Bay: deleted
)

T2026 = datetime(2026, 8, 20, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def cty():
    return CtyDat(DATA / "cty_sample.dat")


@pytest.fixture
def lb():
    log = Logbook(account=Account.simple("N4LR", "EM50"))
    log.add_lotw_adif(LOTW)
    return log


def spot(cty, lb, call, freq, grid=None, comment="", when=T2026):
    s = enrich(Spot(dx_call=call, freq_khz=freq, spotter="N4LR", time=when, comment=comment), cty)
    s.dx_grid = grid
    s.needs = NeedsProvider(lb)(s)
    return s


# ------------------------------------------------------------ ADIF


def test_adif_trusts_lengths():
    h, r = parse_adif("<eoh><COMMENT:9>a <b> c d<CALL:4>W1AW<eor>")
    assert r == [{"COMMENT": "a <b> c d", "CALL": "W1AW"}]


def test_adif_no_header_and_missing_last_eor():
    h, r = parse_adif("<call:4>W1AW<eor><call:4>K1AB")
    assert h == {} and [x["CALL"] for x in r] == ["W1AW", "K1AB"]


def test_adif_header_and_type_indicator():
    h, r = parse_adif("hdr <ADIF_VER:5>3.1.4 <eoh> <FREQ:6:N>14.025<EOR>")
    assert h == {"ADIF_VER": "3.1.4"} and r == [{"FREQ": "14.025"}]


# ------------------------------------------------------------ logbook


def test_confirmed_vs_worked(lb):
    assert 339 in lb.confirmed_dxcc
    assert 230 in lb.worked_dxcc and 230 not in lb.confirmed_dxcc
    assert (339, "20m") in lb.confirmed_band
    assert (339, "CW") in lb.confirmed_mode


def test_dxcc_zero_ignored(lb):
    assert 0 not in lb.worked_dxcc


def test_deleted_entity_not_counted(lb):
    assert 488 in lb.confirmed_dxcc  # kept in the data...
    st = lb.stats()
    assert st["dxcc_confirmed"] == 2  # ...but only 339 and 291 count
    assert st["dxcc_total"] == 340


def test_challenge_slots(lb):
    st = lb.stats()
    assert st["challenge_slots"] == 2  # 339/20m, 291/6m
    assert st["challenge_by_band"]["20m"] == 1 and "60m" not in st["challenge_by_band"]


def test_grids_home_grid_filter_and_vucc_grids(lb):
    assert lb.confirmed_grids["6m"] == {"EM12", "DM79", "DN70"}  # FN42 was from EM73


def test_grids_without_account():
    log = Logbook()
    log.add_lotw_adif(LOTW)
    assert "FN42" in log.confirmed_grids["6m"]


def test_switching_accounts_needs_no_new_download(lb):
    assert "FN42" not in lb.confirmed_grids["6m"]
    lb.account = Account.simple("N4LR", "EM73")
    assert lb.confirmed_grids["6m"] == {"FN42"}
    lb.account = Account(name="both", callsign="N4LR", grids=("EM50", "EM73"))
    assert lb.confirmed_grids["6m"] == {"EM12", "DM79", "DN70", "FN42"}


def test_qso_without_my_grid_counts_for_every_account():
    log = Logbook(account=Account.simple("N4LR", "EM50"))
    log.add_qso(dxcc=291, band="6m", confirmed=True, grids=["EN61"])
    assert "EN61" in log.confirmed_grids["6m"]
    log.account = Account.simple("N4LR", "EM73")
    assert "EN61" in log.confirmed_grids["6m"]


def test_imported_grid_credits_per_account(lb):
    pasted = """Grid   Date        Call    Credit
    EM12   2001-06-03  W5XYZ   Paper
    fm19   1999-07-04  K3ABC   Paper
    EL98   2003-06-21  N4ZZZ   LoTW
    Total: 3"""
    assert lb.import_grid_credits("N4LR-EM50", "6m", pasted) == 3
    assert {"FM19", "EL98"} <= lb.confirmed_grids["6m"]
    assert lb.import_grid_credits("N4LR-EM50", "6m", pasted) == 0  # already there
    lb.account = Account.simple("N4LR", "EM73")
    assert "FM19" not in lb.confirmed_grids["6m"]  # imported for the other account only


def test_ffma_count(lb):
    st = lb.stats()
    assert st["account"] == "N4LR-EM50"
    assert st["ffma_total"] == 488
    assert st["ffma_confirmed"] == len(lb.confirmed_grids["6m"] & ffma_grids())


def test_old_logbook_file_still_loads(tmp_path):
    import json

    old = {"version": 1, "home_grid": "EM50", "confirmed_dxcc": [339],
           "confirmed_grids": {"6m": ["EM12"]}, "worked_grids": {"6m": ["EM12", "EM13"]}}
    p = tmp_path / "old.json"
    p.write_text(json.dumps(old))
    log = Logbook.load(p)
    log.account = Account.simple("N4LR", "EM50")
    assert log.confirmed_grids["6m"] == {"EM12"} and "EM13" in log.worked_grids["6m"]


def test_marathon_by_year(lb):
    assert lb.marathon_dxcc[2026] == {339, 291}
    assert lb.marathon_dxcc[2025] == {230}
    assert 25 in lb.marathon_zones[2026]


def test_lotw_bookmark(lb):
    assert lb.lotw_last_qsl == "2026-08-15 21:30:28"


def test_save_load_round_trip(lb, tmp_path):
    lb.import_grid_credits("N4LR-EM50", "6m", "EL98")
    p = tmp_path / "logbook.json"
    lb.save(p)
    back = Logbook.load(p)
    assert back.to_dict() == lb.to_dict()
    assert back.account == lb.account and back.confirmed_grids == lb.confirmed_grids


def test_paper_cards(cty):
    log = Logbook()
    csv_text = (
        "callsign,prefix,band,date\n"
        "VE1AI/1,CY0,160M,12/01/1980\n"  # prefix column wins: Sable, not Canada
        "IS0/K7QB,IS0,160M,02/21/2009\n"
        ",,20M,1/1/2000\n"  # no call, no prefix
        "EL2DX,EL,99M,01/11/2009\n"  # bad band
    )
    added, problems = log.add_paper_cards_csv(csv_text, cty)
    assert added == 2 and len(problems) == 2
    assert (211, "160m") in log.confirmed_band  # Sable Island
    assert (225, "160m") in log.confirmed_band  # Sardinia


def test_paper_card_dxcc_column(cty):
    log = Logbook()
    added, _ = log.add_paper_cards_csv("callsign,band,date,dxcc,mode\nXX1X,20M,1/1/2000,24,CW\n", cty)
    assert added == 1 and (24, "CW") in log.confirmed_mode


# ------------------------------------------------------------ needs


def test_needs_new_one(cty, lb):
    s = spot(cty, lb, "VP8LP", 14025, comment="CW")
    assert {N.NEW_DXCC, N.NEW_BAND_DXCC, N.NEW_MODE_DXCC, N.NEW_MARATHON_DXCC} <= s.needs


def test_needs_unconfirmed(cty, lb):
    s = spot(cty, lb, "DL1ABC", 7025, comment="CW")
    assert N.UNCONFIRMED_DXCC in s.needs and N.NEW_DXCC not in s.needs


def test_needs_confirmed_slot(cty, lb):
    s = spot(cty, lb, "JA7XYZ", 14025, comment="CW")
    assert N.NEW_DXCC not in s.needs
    assert N.NEW_BAND_DXCC not in s.needs
    assert N.NEW_MODE_DXCC not in s.needs
    assert N.NEW_MARATHON_DXCC not in s.needs


def test_needs_new_band(cty, lb):
    s = spot(cty, lb, "JA7XYZ", 21025, comment="CW")
    assert N.NEW_BAND_DXCC in s.needs and N.NEW_MODE_DXCC not in s.needs


def test_needs_new_mode(cty, lb):
    s = spot(cty, lb, "JA7XYZ", 14074.5)  # FT8 -> DIGI
    assert N.NEW_MODE_DXCC in s.needs


def test_needs_marathon_new_year(cty, lb):
    s = spot(cty, lb, "JA7XYZ", 14025, comment="CW", when=datetime(2027, 1, 1, tzinfo=timezone.utc))
    assert {N.NEW_MARATHON_DXCC, N.NEW_MARATHON_ZONE} <= s.needs


def test_needs_grids(cty, lb):
    assert N.NEW_FFMA_GRID not in spot(cty, lb, "W5ABC", 50313, grid="EM12").needs  # worked
    s = spot(cty, lb, "W1ABC", 50313, grid="FN42")  # only worked from another grid
    assert {N.NEW_FFMA_GRID, N.NEW_BAND_GRID, N.NEW_GRID} <= s.needs
    s = spot(cty, lb, "W5ABC", 144174, grid="EM12")  # 2m: new band grid, not FFMA
    assert N.NEW_BAND_GRID in s.needs and N.NEW_FFMA_GRID not in s.needs and N.NEW_GRID not in s.needs


def test_needs_bad_or_missing_grid(cty, lb):
    assert not {N.NEW_GRID, N.NEW_BAND_GRID} & spot(cty, lb, "W5ABC", 50313, grid="XX99").needs
    assert not {N.NEW_GRID, N.NEW_BAND_GRID} & spot(cty, lb, "W5ABC", 50313, grid=None).needs


def test_no_dxcc_tags_for_unknown_entity(cty, lb):
    s = spot(cty, lb, "W1AW/MM", 14025)
    assert not s.needs & {N.NEW_DXCC, N.NEW_BAND_DXCC, N.UNCONFIRMED_DXCC}


def test_ffma_list():
    g = ffma_grids()
    assert len(g) == 488 and "EM50" in g and "FN42" in g


# ------------------------------------------------------------ DXCC award record


CREDITS = (
    "<PROGRAMID:17>LoTW qslcards.php<APP_LoTW_DXCCRecord_Entity:3>291<eoh>\n"
    + rec(CALL="VP8PJ", QSO_DATE="19950101", BAND="17M", MODE="CW", DXCC="240",
          APP_LoTW_CREDIT_GRANTED="DXCC-M,DXCC-CW,DXCC-17,DXCC-CHAL,DXCC-5B")
    + rec(CALL="3Y0J", QSO_DATE="20230201", BAND="20M", DXCC="24", APP_LoTW_MODE="PHONE",
          APP_LoTW_CREDIT_GRANTED="DXCC-PH,DXCC-20")
    + rec(CALL="KC6", QSO_DATE="1980", BAND="160M", DXCC="22", APP_LoTW_CREDIT_GRANTED="DXCC-CHAL")
    + rec(CALL="ZS9X", QSO_DATE="19900101", DXCC="488", APP_LoTW_CREDIT_GRANTED="DXCC-M")  # deleted
    + "<APP_LoTW_EOF:3>yes\n"
)


def test_dxcc_credits():
    log = Logbook()
    assert log.add_dxcc_credits_adif(CREDITS) == 4
    assert log.dxcc_entity == 291
    assert {240, 24, 22, 488} <= log.confirmed_dxcc
    assert (240, "CW") in log.confirmed_mode and (24, "PHONE") in log.confirmed_mode
    assert (240, "17m") in log.confirmed_band and (24, "20m") in log.confirmed_band
    assert (22, "160m") in log.confirmed_band  # Challenge-only credit: band from BAND field
    st = log.stats()
    assert st["dxcc_confirmed"] == 3  # deleted 488 not counted
    assert st["dxcc_by_mode"] == {"CW": 1, "PHONE": 1, "DIGI": 0}
    assert st["challenge_slots"] == 3


def test_qsl_from_outside_your_entity_does_not_count_for_dxcc():
    log = Logbook()
    log.add_dxcc_credits_adif(CREDITS)  # learns entity 291
    log.add_lotw_adif("<eoh>" + rec(CALL="JA1ABC", BAND="20M", MODE="CW", DXCC="339", QSO_DATE="20260101",
                                    QSL_RCVD="Y", MY_DXCC="51"))  # operated from KP4-ish elsewhere
    assert 339 not in log.confirmed_dxcc and 339 in log.worked_dxcc
    log.add_lotw_adif("<eoh>" + rec(CALL="JA1ABC", BAND="20M", MODE="CW", DXCC="339", QSO_DATE="20260102",
                                    QSL_RCVD="Y", MY_DXCC="291"))
    assert 339 in log.confirmed_dxcc


def test_band_matrix_and_60m(cty):
    log = Logbook()
    log.add_qso(dxcc=339, band="20m", confirmed=True)
    log.add_qso(dxcc=339, band="60m", confirmed=True)
    log.add_qso(dxcc=488, band="20m", confirmed=True)  # deleted entity: not in the matrix
    m = log.band_matrix()
    assert len(m) == 340 and m[339] == {"20m", "60m"} and m[1] == set() and 488 not in m
    st = log.stats()
    assert st["slots_60m"] == 1 and st["challenge_slots"] == 1  # 60m kept out of Challenge


def test_cty_prefix_for(cty):
    assert cty.prefix_for(247) == "1S"  # Spratly: ARRL lists no prefix
    assert cty.prefix_for(339) == "JA"
    assert cty.prefix_for(248) == "I"  # Italy, not the WAE Sicily entry


def test_grid_details_keep_earliest_confirming_qso():
    log = Logbook(account=Account.simple("N4LR", "EM50"))
    log.add_lotw_adif("<eoh>"
        + rec(CALL="W5LATE", BAND="6M", MODE="FT8", DXCC="291", QSO_DATE="20250701", QSL_RCVD="Y",
              GRIDSQUARE="EM12", MY_GRIDSQUARE="EM50")
        + rec(CALL="W5EARLY", BAND="6M", MODE="FT8", DXCC="291", QSO_DATE="20200601", QSL_RCVD="Y",
              GRIDSQUARE="EM12aa", MY_GRIDSQUARE="EM50")
        + rec(CALL="W5NOQSL", BAND="6M", MODE="FT8", DXCC="291", QSO_DATE="20190101", QSL_RCVD="N",
              GRIDSQUARE="EM12", MY_GRIDSQUARE="EM50")
        + rec(CALL="K1AWAY", BAND="6M", MODE="FT8", DXCC="291", QSO_DATE="20200101", QSL_RCVD="Y",
              GRIDSQUARE="FN42", MY_GRIDSQUARE="EM73"))
    det = log.grid_details("6m")
    assert det == {"EM12": ("W5EARLY", "2020-06-01")}  # unconfirmed and other-account QSOs ignored


def test_grid_details_survive_save(tmp_path):
    log = Logbook()
    log.add_qso(call="w5xyz", dxcc=291, band="6m", confirmed=True, grids=["EM12"],
                qso_date=__import__("datetime").date(2024, 6, 30))
    log.last_sync = "2026-12-01 20:00 UTC"
    p = tmp_path / "l.json"
    log.save(p)
    back = Logbook.load(p)
    assert back.grid_details("6m") == {"EM12": ("W5XYZ", "2024-06-30")}
    assert back.last_sync == "2026-12-01 20:00 UTC"



def test_mode_matrix_for_the_dxcc_tab():
    lb = Logbook()
    lb.add_qso(dxcc=339, band="20m", mode_group="CW", confirmed=True)
    lb.add_qso(dxcc=339, band="20m", mode_group="DIGI", confirmed=True)
    lb.add_qso(dxcc=1, band="40m", mode_group="PHONE", confirmed=False)  # worked only
    m = lb.mode_matrix()
    assert m[339] == {"MIXED", "CW", "DIGI"}
    assert m[1] == set()
