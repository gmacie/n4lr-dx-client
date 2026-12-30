from app.dialects import CC, dialect_for


def test_which_dialect():
    assert dialect_for("cc") is CC
    assert dialect_for("") is CC  # not known yet: CC Cluster, as before
    for key in ("dxspider", "arcluster", "gocluster"):
        d = dialect_for(key)
        assert d.key == key and not d.band_filter and not d.time_filter and d.note is not None


def test_cc_commands_are_unchanged():
    assert CC.ask_bands() == "SH/FILTER DXBM"
    assert CC.ask_times() == "SH/FILTER BANDTIME"
    assert CC.tell_bands({"20-FM", "2-CW"}) == ["SET/FILTER DXBM/OFF", "SET/FILTER DXBM/REJECT 2-CW,20-FM"]
    assert CC.tell_bands(set()) == ["SET/FILTER DXBM/OFF"]
    assert CC.startup(["set/ve7cc"], {"cc": ["ignored"]}, "N4LR-22") == ["set/ve7cc"]
    assert [b.command for b in CC.quick_buttons()] == ["SH/SETTINGS", "SH/FILTER"]


def test_cc_reads_its_replies():
    r = CC.read("DX BandMode Filter set to Reject: 80-CW,2-CW")
    assert r.kind == "rejected" and r.slots == {"80-CW", "2-CW"}
    assert CC.read("DX BandMode Filter set to Reject: ").slots == frozenset()
    assert CC.read("Invalid Filter = 2-FM").slot == "2-FM"
    t = CC.read("DX Spot BandTime Filter/160 set to Pass 2200 - 1230")
    assert (t.kind, t.band, t.start, t.stop) == ("time", "160", "2200", "1230")
    assert CC.read("DX de K1TTT: 14025.0 3W9A CW 22 dB 1829Z") is None


def test_other_nodes_get_no_cc_commands():
    ar = dialect_for("arcluster")
    assert ar.ask_bands() is None and ar.ask_times() is None
    assert ar.tell_bands({"20-CW"}) == [] and ar.tell_times({"160": ("2200", "1230")}) == []
    assert ar.read("DX BandMode Filter set to Reject: 80-CW") is None  # not acted on there
    assert [b.command for b in ar.quick_buttons()] == ["SHOW STATION"]  # not CC's two
    assert ar.startup(["set/ve7cc"], {"arcluster": ["Set Dx Filter Call={call}", " "]}, "n4lr-22") == \
        ["Set Dx Filter Call=N4LR-22"]


def test_station_details_in_each_dialect():
    from app.dialects import Station

    st = Station("Gordy", "Somewhere,  AR", "em34ru")
    assert CC.station(st) == ["SET/NAME Gordy", "SET/QTH Somewhere, AR", "SET/QRA EM34RU"]
    assert dialect_for("arcluster").station(st) == [
        "SET STATION NAME Gordy", "SET STATION QTH Somewhere, AR", "SET STATION GRID EM34RU"]
    assert dialect_for("dxspider").station(st)[2] == "set/qra EM34RU"
    assert dialect_for("gocluster").station(st) == ["SET GRID EM34RU"]  # GoCluster keeps only the grid
    assert CC.station(Station(name="Gordy")) == ["SET/NAME Gordy"]  # blank boxes: nothing sent
    assert CC.station(Station()) == []
    assert [b.command for b in dialect_for("arcluster").quick_buttons()] == ["SHOW STATION"]
    assert dialect_for("gocluster").quick_buttons() == ()


def test_station_goes_after_startup():
    from app.dialects import Station
    from services.cluster import ClusterConfig, startup_commands

    cfg = ClusterConfig(init_commands=["set/ve7cc"], other_init={"arcluster": ["set beacon output off"]},
                        station=Station(name="Gordy", grid="EM34"))
    assert startup_commands(cfg, "cc") == ["set/ve7cc", "SET/NAME Gordy", "SET/QRA EM34"]
    assert startup_commands(cfg, "arcluster") == [
        "set beacon output off", "SET STATION NAME Gordy", "SET STATION GRID EM34"]


def test_wwv_and_wcy_commands():
    assert CC.reports("wcy", 5) == "SH/WCY/5"
    assert dialect_for("arcluster").reports("wwv", 25) == "SH/WWV/25"
    assert dialect_for("dxspider").reports("wcy", 5) == "sh/wcy 5"  # "SH/WCY/5": Unknown command on EA2CW-2


def test_state_filter_commands():
    assert CC.state_filter and not dialect_for("arcluster").state_filter
    assert CC.ask_states("dx") == "SH/FILTER DXSTATE" and CC.ask_states("spotter") == "SH/FILTER DOS"
    assert CC.tell_states("dx", "pass", {"vt", "NH"}) == ["SET/FILTER DXSTATE/PASS NH,VT"]
    assert CC.tell_states("spotter", "reject", {"TX"}) == ["SET/FILTER DOS/REJECT TX"]
    assert CC.tell_states("dx", "pass", set()) == ["SET/FILTER DXSTATE/OFF"]
    assert dialect_for("dxspider").tell_states("dx", "pass", {"VT"}) == []


def test_state_filter_replies():
    r = CC.read("DX State Filter set to Pass: VT,NH,ME")
    assert (r.kind, r.which, r.action, r.slots) == ("states", "dx", "pass", {"VT", "NH", "ME"})
    r = CC.read("DX Origination State Filter set to Reject: TX, OK")
    assert (r.which, r.action, r.slots) == ("spotter", "reject", {"TX", "OK"})
    assert CC.read("DX State Filter set OFF").action == "off"
    assert CC.read("DX BandMode Filter set to Reject: 2-CW").kind == "rejected"  # still DXBM
    assert CC.read("BandTime Filter set OFF") is None or CC.read("BandTime Filter set OFF").kind != "states"
    assert CC.read("DX de K1TTT: 14025.0 W1AW CW 22 dB 1829Z VT") is None


def test_state_filter_replies_from_n4zkf():
    r = CC.read("DX State Filter/All set to Reject: AR,LA,MS,NM,OK,TX")
    assert (r.which, r.filter_band, r.action, r.slots) == ("dx", "All", "reject", {"AR", "LA", "MS", "NM", "OK", "TX"})
    r = CC.read("DX State Filter/20 set to Reject: IL,IN,WI")
    assert (r.filter_band, r.slots) == ("20", {"IL", "IN", "WI"})
    r = CC.read("DX Spot Orig State Filter/All set OFF")
    assert (r.which, r.filter_band, r.action) == ("spotter", "All", "off")
    assert CC.read("DX State Filter/All set OFF").which == "dx"
    assert CC.tell_states("dx", "reject", {"IL", "WI"}, "20") == ["SET/FILTER DXSTATE/20/REJECT IL,WI"]
