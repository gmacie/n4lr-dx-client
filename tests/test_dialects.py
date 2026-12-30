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
