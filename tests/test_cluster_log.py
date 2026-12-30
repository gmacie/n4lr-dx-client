

def test_spots_go_to_their_own_file(tmp_path):
    from services.cluster_log import ClusterLogFile

    f = ClusterLogFile(tmp_path / "cluster.log")
    f.note("Connected to ws7i.ewarg.org")
    f.sent("SHOW STATION")
    f.received("Station information for: N4LR-22")
    f.received("DX de ON6URE-1-#:10115.0  CT8/DM9EE    CW 5 dB 30 WPM CQ             0015Z")
    f.received("CC11^14025.0^3W9A^30-Dec-2026^1829Z^CW 22 dB^K1TTT-#^...")
    f.close()
    talk = (tmp_path / "cluster.log").read_text()
    spots = (tmp_path / "spots.log").read_text()
    assert "> SHOW STATION" in talk and "Station information" in talk and "== Connected" in talk
    assert "DX de" not in talk and "CC11^" not in talk
    assert "DX de ON6URE" in spots and "CC11^14025.0" in spots and "SHOW STATION" not in spots
