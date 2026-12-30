from datetime import datetime, timezone

from app import alerts as A
from engine.logbook import Logbook
from engine.spot import Spot
from engine.states import was_state
from engine.status import NeedsProvider

LOTW = """<PROGRAMID:4>LoTW<APP_LOTW_LASTQSL:19>2026-12-01 00:00:00<EOH>
<CALL:4>W1AW<BAND:3>20M<MODE:2>CW<QSO_DATE:8>20260101<QSL_RCVD:1>Y<DXCC:3>291<STATE:2>CT<STATION_CALLSIGN:4>N4LR<MY_STATE:2>MS<EOR>
<CALL:4>W1XX<BAND:4>160M<MODE:2>CW<QSO_DATE:8>20100101<QSL_RCVD:1>Y<DXCC:3>291<STATE:2>VT<STATION_CALLSIGN:4>N4LR<MY_STATE:2>FL<EOR>
<CALL:5>K3XYZ<BAND:3>40M<MODE:3>SSB<QSO_DATE:8>20260102<QSL_RCVD:1>Y<DXCC:3>291<STATE:2>DC<EOR>
<CALL:5>VE3AB<BAND:3>20M<MODE:2>CW<QSO_DATE:8>20260103<QSL_RCVD:1>Y<DXCC:1>1<STATE:2>ON<EOR>
<CALL:5>KL7AA<BAND:3>20M<MODE:3>FT8<QSO_DATE:8>20260104<QSL_RCVD:1>N<DXCC:1>6<STATE:2>AK<EOR>
"""


def test_was_state():
    assert was_state("dc") == "MD" and was_state("VT") == "VT" and was_state("ON") is None
    assert was_state("ON", 1) is None and was_state("AK", 6) == "AK" and was_state("TX", 1) is None


def test_lotw_states():
    lb = Logbook()
    lb.add_lotw_adif(LOTW)
    assert lb.state_mark("CT") == "conf" and lb.state_mark("CT", "20m") == "conf" and lb.state_mark("CT", "CW") == "conf"
    assert lb.state_mark("CT", "40m") == ""
    assert lb.state_mark("MD", "PHONE") == "conf"  # DC counts as Maryland
    assert lb.state_mark("AK") == "worked"  # not confirmed
    assert lb.was() == {"confirmed": 3, "paper": 0, "worked": 4}  # everywhere
    lb2 = Logbook.from_dict(lb.to_dict())
    assert lb2.state_confirmed == lb.state_confirmed and lb2.state_worked == lb.state_worked


def test_states_from_the_saved_file_once():
    lb = Logbook()
    assert lb.add_lotw_states(LOTW) == 3 and lb.state_mark("CT") == "conf" and lb.states_version == 2
    assert lb.state_mark("AK") == ""  # unconfirmed records aren't read here


def test_adif_paper_and_worked():
    lb = Logbook()
    adif = ("<EOH><CALL:4>W7XX<BAND:3>17M<MODE:2>CW<QSO_DATE:8>20250101<DXCC:3>291<STATE:2>WY<QSL_RCVD:1>Y<EOR>"
            "<CALL:4>W0XX<BAND:3>17M<MODE:2>CW<QSO_DATE:8>20250101<DXCC:3>291<STATE:2>ND<EOR>")
    lb.add_worked_adif(adif)
    assert lb.state_mark("WY", "17m") == "paper" and lb.state_mark("ND") == "worked"
    assert lb.was()["confirmed"] == 1 and lb.was()["paper"] == 1


def _spot(state, band="20m", dxcc=291):
    return Spot(dx_call="W1XX", freq_khz=14025.0, spotter="K1TTT", time=datetime(2026, 12, 30, tzinfo=timezone.utc),
                band=band, mode="CW", mode_group="CW", dx_dxcc=dxcc, dx_state=state)


def test_needs_tags():
    lb = Logbook()
    lb.add_lotw_adif(LOTW)
    needs = NeedsProvider(lb)
    assert "new_state" in needs(_spot("NH")) and "new_band_state" in needs(_spot("NH"))
    assert "new_state" not in needs(_spot("CT")) and "new_band_state" not in needs(_spot("CT"))
    assert "new_band_state" in needs(_spot("CT", band="40m"))
    assert not {"new_state", "new_band_state"} & needs(_spot("ON", dxcc=1))  # a province isn't WAS


def test_alarm_state_field():
    f = A.AlertForm(name="VT", states=["VT", "NH"])
    assert not f.problems()
    t = f.to_trigger()
    assert t.matches(_spot("VT")) and not t.matches(_spot("ME")) and not t.matches(_spot(None))
    assert A.AlertForm.from_trigger(t).states == ["NH", "VT"]
    assert A.AlertForm(name="x", states=["XX"]).problems()


def test_was_counts_one_place():
    lb = Logbook()
    lb.add_lotw_adif(LOTW)
    assert lb.was_places() == [("N4LR/FL", 1), ("N4LR/MS", 1)] or set(lb.was_places()) == {("N4LR/FL", 1), ("N4LR/MS", 1)}
    assert lb.state_mark("VT", "160m") == "conf"  # everywhere: the Florida QSO counts
    lb.was_place = "N4LR/MS"
    assert lb.state_mark("VT", "160m") == "" and lb.state_mark("CT", "20m") == "conf"
    assert lb.state_mark("MD", "PHONE") == "conf"  # no MY_STATE: counts everywhere
    lb2 = Logbook.from_dict(lb.to_dict())
    assert lb2.was_place == "N4LR/MS" and lb2.state_mark("VT", "160m") == ""


def test_old_test_build_logbook_is_read_again():
    lb = Logbook()
    lb.add_lotw_adif(LOTW)
    d = lb.to_dict()
    d["state_confirmed"] = [x[:2] for x in d["state_confirmed"]]  # as 0.9.32 test builds saved them
    d.pop("states_version")
    old = Logbook.from_dict(d)
    assert old.states_version == 0  # startup drops the ones without a place and re-reads the saved file
