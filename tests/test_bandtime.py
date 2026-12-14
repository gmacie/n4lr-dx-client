from app import bandtime as BT


def test_reads_the_nodes_answer():
    assert BT.parse_line("DX Spot BandTime Filter/160 set to Pass 2200 - 1230") == ("160", "2200", "1230")
    assert BT.parse_line("DX Spot BandTime Filter/80  set to Pass 2200 - 1230") == ("80", "2200", "1230")
    assert BT.parse_line("DX BandMode Filter set to Reject: 80-CW") is None


def test_check_and_tell():
    times, problem = BT.check({"160": ("2200", "1230"), "40": ("930", "13:00"), "20": ("", "")})
    assert problem == "" and times == {"160": ("2200", "1230"), "40": ("0930", "1300")}
    assert BT.tell_commands(times) == ["SET/FILTER BANDTIME/OFF", "SET/FILTER/160 BANDTIME/PASS 2200,1230",
                                       "SET/FILTER/40 BANDTIME/PASS 0930,1300", "SH/FILTER BANDTIME"]
    assert BT.tell_commands({}) == ["SET/FILTER BANDTIME/OFF", "SH/FILTER BANDTIME"]
    assert BT.check({"30": ("2130", "")})[1].startswith("30m: give both")
    assert BT.check({"30": ("2560", "0100")})[1].startswith("30m: times are UTC")
    assert BT.check({"30": ("1200", "1200")})[1].startswith("30m: Start and Stop are the same")
