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
    assert dxbm.tell_commands({"40-RTTY", "80-CW", "MW-MW"}) == [
        "SET/FILTER DXBM/OFF", "SET/FILTER DXBM/REJECT 80-CW,40-RTTY,MW-MW"]
    # a slot the grid doesn't know is still passed on, at the end
    assert dxbm.tell_commands({"23-CW", "80-CW"})[1] == "SET/FILTER DXBM/REJECT 80-CW,23-CW"
