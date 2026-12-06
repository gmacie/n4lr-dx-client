from app import columns as C

KNOWN = ["time", "band", "freq", "dx_call", "dxcc", "spotter", "alerts", "comment"]


def test_move_left_right_and_ends():
    o = ["time", "band", "dx_call", "comment"]
    assert C.move(o, "dx_call", -1) == ["time", "dx_call", "band", "comment"]
    assert C.move(o, "dx_call", 1) == ["time", "band", "comment", "dx_call"]
    assert C.move(o, "time", -1) == o and C.move(o, "comment", 1) == o
    assert C.move(o, "spotter", 1) == o  # hidden: nothing to move


def test_toggle_adds_at_end_and_keeps_one():
    assert C.toggle(["time", "dx_call"], "spotter", True) == ["time", "dx_call", "spotter"]
    assert C.toggle(["time", "dx_call"], "time", False) == ["dx_call"]
    assert C.toggle(["dx_call"], "dx_call", False) == ["dx_call"]


def test_rows_shown_first_in_order_then_hidden():
    r = C.rows(["comment", "dx_call", "bogus", "dx_call"], KNOWN)
    assert r[:2] == [("comment", True), ("dx_call", True)]
    assert [k for k, on in r if not on] == ["time", "band", "freq", "dxcc", "spotter", "alerts"]
