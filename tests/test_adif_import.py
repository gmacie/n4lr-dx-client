from engine.logbook import Logbook, skip_line

ADIF = """Exported by my logger
<ADIF_VER:5>3.1.4 <EOH>
<CALL:5>JA1AA <BAND:3>20m <MODE:2>CW <DXCC:3>339 <EOR>
<CALL:5>G3XYZ <BAND:3>40m <MODE:3>FT8 <DXCC:3>223 <EOR>
<CALL:5>W1ABC <BAND:3>15m <MODE:3>SSB <DXCC:3>291 <EOR>
<CALL:4>XX9Q <BAND:3>15m <MODE:3>SSB <EOR>
"""


class FakeCty:
    def lookup(self, call):
        class L: dxcc = 152
        return L() if call == "XX9Q" else None


def test_import_adds_worked_only():
    lb = Logbook()
    out = lb.add_worked_adif(ADIF, None, file="log.adi", when="2026-12-14")
    assert (out["qsos"], out["used"], out["skipped"]) == (4, 3, 1)
    assert out["skips"][0]["call"] == "XX9Q" and "CTY.DAT isn't loaded" in out["skips"][0]["reason"]
    assert lb.worked_dxcc == {339, 223, 291}
    assert (339, "CW") in lb.worked_mode and (223, "DIGI") in lb.worked_mode and (291, "PHONE") in lb.worked_mode
    assert (339, "20m") in lb.worked_band
    assert not lb.confirmed_dxcc
    assert lb.adif_import == {"file": "log.adi", "when": "2026-12-14", "qsos": 3, "paper": 0}


def test_missing_dxcc_uses_cty():
    lb = Logbook()
    out = lb.add_worked_adif(ADIF, FakeCty())
    assert out["skipped"] == 0 and 152 in lb.worked_dxcc


def test_worked_matrix_and_round_trip():
    lb = Logbook()
    lb.add_worked_adif(ADIF, None)
    m = lb.worked_mode_matrix()
    assert m[339] == {"MIXED", "CW"}
    assert lb.mode_matrix()[339] == set()  # worked is not confirmed
    lb2 = Logbook.from_dict(lb.to_dict())
    assert lb2.worked_mode == lb.worked_mode and lb2.adif_import == lb.adif_import
    assert lb2.worked_band_matrix()[339] == {"20m"}


def test_every_skip_has_a_reason():
    text = """<EOH>
<BAND:3>20m <MODE:2>CW <DXCC:3>339 <EOR>
<CALL:8>K1ABC/MM <QSO_DATE:8>20260101 <BAND:3>20m <MODE:3>SSB <DXCC:1>0 <EOR>
<CALL:5>X1XXX <BAND:3>20m <MODE:2>CW <DXCC:3>999 <EOR>
<CALL:5>ZZ9ZZ <BAND:3>20m <MODE:2>CW <EOR>
<CALL:5>JA1AA <BAND:3>20m <MODE:2>CW <DXCC:3>339 <EOR>
"""
    out = Logbook().add_worked_adif(text, FakeCty())
    assert (out["qsos"], out["used"], out["skipped"]) == (5, 1, 4)
    why = [s["reason"] for s in out["skips"]]
    assert why[0] == "no CALL field"
    assert why[1].startswith("DXCC 0")
    assert why[2] == "DXCC 999 isn't a known entity number"
    assert why[3] == "no DXCC field, and CTY.DAT has no entity for the call"
    assert skip_line(out["skips"][1]) == ("QSO 2: K1ABC/MM 20260101 20m SSB: "
                                          "DXCC 0: not a DXCC entity (maritime or aeronautical mobile, or none)")
    assert skip_line(out["skips"][0]).startswith("QSO 1: (no call) 20m CW: ")


PAPER = """<EOH>
<CALL:5>7X5CY <BAND:3>20m <MODE:2>CW <DXCC:3>400 <QSL_RCVD:1>Y <EOR>
<CALL:5>JA1AA <BAND:3>15m <MODE:3>FT8 <DXCC:3>339 <QSL_RCVD:1>N <EOR>
<CALL:5>JA1BB <BAND:3>40m <MODE:2>CW <DXCC:3>339 <QSL_RCVD:1>V <EOR>
"""


def test_paper_card_is_confirmed_with_a_star():
    from engine import NeedsProvider, Spot
    lb = Logbook()
    lb.add_qso(dxcc=339, band="40m", mode_group="CW", confirmed=True)  # LoTW has JA on 40m CW
    out = lb.add_worked_adif(PAPER, None)
    assert out["paper"] == 2 and lb.adif_import["paper"] == 2
    # 7X (Algeria) by paper only: confirmed, and starred
    assert lb.mode_matrix()[400] == {"MIXED", "CW"}
    assert lb.paper_mode_matrix()[400] == {"MIXED", "CW"}
    assert lb.band_matrix()[400] == {"20m"} and lb.paper_band_matrix()[400] == {"20m"}
    # JA 40m CW is a paper card too, but LoTW has it: no star
    assert 339 not in lb.paper_band_matrix()
    # JA 15m FT8 has no card: worked only
    assert "DIGI" in lb.worked_mode_matrix()[339] and "DIGI" not in lb.mode_matrix()[339]
    assert lb.stats()["dxcc_confirmed"] == 2
    # a paper card means no ATNO for spots
    spot = Spot(dx_call="7X5CY", freq_khz=14025, spotter="W3LPL", comment="CW")
    spot.dx_dxcc, spot.band, spot.mode_group = 400, "20m", "CW"
    tags = NeedsProvider(lb)(spot)
    assert not ({"new_dxcc", "unconfirmed_dxcc", "new_band_dxcc", "new_mode_dxcc"} & tags)
    # kept when saved
    lb2 = Logbook.from_dict(lb.to_dict())
    assert lb2.paper_band == lb.paper_band and lb2.paper_mode == lb.paper_mode


def test_lotw_later_turns_star_and_w_into_a_plain_check():
    lb = Logbook()
    lb.add_worked_adif(PAPER, None)
    assert lb.paper_band_matrix()[400] == {"20m"}  # ✓* (paper only)
    assert "DIGI" not in lb.mode_matrix()[339]  # W (JA FT8 worked, no card)
    # a later LoTW sync confirms both
    lb.add_qso(dxcc=400, band="20m", mode_group="CW", confirmed=True)
    lb.add_qso(dxcc=339, band="15m", mode_group="DIGI", confirmed=True)
    assert 400 not in lb.paper_band_matrix() and 400 not in lb.paper_mode_matrix()  # plain ✓
    assert "DIGI" in lb.mode_matrix()[339]  # W -> ✓


GRIDS = """<EOH>
<CALL:5>K5ABC <BAND:2>6m <MODE:3>FT8 <DXCC:3>291 <GRIDSQUARE:6>EM12ab <MY_GRIDSQUARE:4>EM50 <QSO_DATE:8>20250612 <QSL_RCVD:1>Y <EOR>
<CALL:5>W5XYZ <BAND:2>6m <MODE:2>CW <DXCC:3>291 <GRIDSQUARE:4>EM13 <QSL_RCVD:1>N <EOR>
<CALL:5>N0GRL <BAND:2>6m <MODE:3>FT8 <DXCC:3>291 <VUCC_GRIDS:9>EN10,EN20 <QSL_RCVD:1>Y <EOR>
"""


def test_paper_card_grids_count_for_vucc_and_are_marked():
    lb = Logbook()
    lb.add_qso(dxcc=291, band="6m", confirmed=True, grids=["EM10"], my_grid="EM50", call="K0LTW")
    lb.add_qso(dxcc=291, band="6m", confirmed=True, grids=["EN10"], my_grid="EM50", call="K0LTW")
    lb.add_worked_adif(GRIDS, None)
    assert lb.confirmed_grids["6m"] == {"EM10", "EN10", "EM12", "EN20"}  # EM13: no card
    assert lb.paper_grids("6m") == {"EM12", "EN20"}  # EN10 is on LoTW too: plain check
    assert lb.paper_count("6m") == 2
    assert "EM13" in lb.worked_grids["6m"]
    assert lb.grid_details("6m")["EM12"] == ("K5ABC", "2025-06-12")
    assert lb.grid_details("6m")["EN10"][0] == "K0LTW"  # LoTW's credit shown when it has one
    # LoTW confirms EM12 later: no star any more
    lb.add_qso(dxcc=291, band="6m", confirmed=True, grids=["EM12"], my_grid="EM50", call="K5ABC")
    assert lb.paper_grids("6m") == {"EN20"}
    lb2 = Logbook.from_dict(lb.to_dict())
    assert lb2.paper_grids("6m") == {"EN20"} and lb2.grid_details("6m")["EN20"][0] == "N0GRL"


def test_paper_counts_for_dxcc_and_challenge():
    lb = Logbook()
    lb.add_qso(dxcc=339, band="20m", mode_group="CW", confirmed=True)
    lb.add_worked_adif(PAPER, None)  # 7X by paper on 20m; JA 40m by paper, LoTW has JA
    assert lb.paper_count("dxcc") == 1  # 7X only: JA is on LoTW
    assert lb.paper_count("slots") == 2  # 7X 20m, JA 40m


def test_compare_grids_with_a_pasted_lotw_list():
    from engine.accounts import Account
    lb = Logbook()
    lb.account = Account(name="N4LR-EM50", callsign="N4LR", grids=("EM50",))
    for g in ("EM10", "EM11", "EM12"):
        lb.add_qso(dxcc=291, band="6m", confirmed=True, grids=[g], my_grid="EM50", call="K0LTW")
    pasted = "VUCC Account N4LR-EM50\nGrids credited:\nEM10 EM11\nFN31\n"
    out = lb.compare_grids("6m", pasted)
    assert out == {"only_app": ["EM12"], "only_lotw": ["FN31"], "same": 2}  # EM50 from the account name ignored
