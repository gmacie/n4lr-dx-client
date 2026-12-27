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
    assert ar.quick_buttons() == ()
    assert ar.startup(["set/ve7cc"], {"arcluster": ["Set Dx Filter Call={call}", " "]}, "n4lr-22") == \
        ["Set Dx Filter Call=N4LR-22"]
