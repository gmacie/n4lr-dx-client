from engine.logbook import Logbook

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
    assert out == {"qsos": 4, "used": 3, "skipped": 1}
    assert lb.worked_dxcc == {339, 223, 291}
    assert (339, "CW") in lb.worked_mode and (223, "DIGI") in lb.worked_mode and (291, "PHONE") in lb.worked_mode
    assert (339, "20m") in lb.worked_band
    assert not lb.confirmed_dxcc
    assert lb.adif_import == {"file": "log.adi", "when": "2026-12-14", "qsos": 3}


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
