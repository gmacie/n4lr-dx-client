from app import dxbm


def test_reads_the_nodes_answer():
    line = "DX BandMode Filter set to Reject: 80-CW,2-CW,1-CW,70-CW,40-RTTY,2-SSB,1-FM,70-FM,2-FM,1-SSB,70-SSB,MW-MW"
    got = dxbm.parse_reject_line(line)
    assert got == {"80-CW", "2-CW", "1-CW", "70-CW", "40-RTTY", "2-SSB", "1-FM", "70-FM", "2-FM", "1-SSB",
                   "70-SSB", "MW-MW"}
    assert got <= set(dxbm.SLOTS)  # every slot the node used is on the grid
    assert dxbm.parse_reject_line("DX BandMode Filter set to Reject:") == set()
    assert dxbm.parse_reject_line("BandMode Filter set to 0/0") is None
    assert dxbm.parse_reject_line("DX de W1AW: 14025.0 K1ABC CW") is None


def test_tell_clears_first_then_rejects_in_grid_order():
    assert dxbm.tell_commands(set()) == ["SET/FILTER DXBM/OFF"]
    assert dxbm.tell_commands({"40-RTTY", "80-CW", "MW-MW", "70-FM", "2-CW"}) == [
        "SET/FILTER DXBM/OFF", "SET/FILTER DXBM/REJECT 80-CW,40-RTTY,70-FM,2-CW,MW-MW"]
    # a slot the grid doesn't know is still passed on, at the end
    assert dxbm.tell_commands({"23-CW", "80-CW"})[1] == "SET/FILTER DXBM/REJECT 80-CW,23-CW"


def test_bands_the_node_sends_nothing_on():
    rej = {"2-CW", "2-SSB", "2-FM", "70-CW", "70-SSB", "70-FM", "80-CW", "1-CW", "1-SSB", "1-FM"}
    assert dxbm.bands_off(rej) == {"2m", "4m"}  # "70-" is 4m (70 MHz); 80m still has digital and phone  # 80m still has digital and phone; 1.25m isn't a Live Spots band
    assert dxbm.bands_off(set()) == set()


def test_no_4m_slot_and_refusals_are_read():
    assert "4-MTR" not in dxbm.SLOTS  # N4ZKF-1: "Invalid Filter = 4-MTR"
    assert dxbm.parse_invalid_line("Invalid Filter = 4-MTR") == "4-MTR"
    assert dxbm.parse_invalid_line("BandMode Filter set to 0/0") is None
