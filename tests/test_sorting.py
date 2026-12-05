from app import sorting
from app.controller import Controller
from app.starter_triggers import starter_triggers
from engine import Spot


def rows(spots, **extra):
    ctl = Controller(starter_triggers(), home_grid="EM50")
    for call, f in spots:
        ctl.on_spot(Spot(dx_call=call, freq_khz=f, spotter="W3LPL"))
    return ctl.visible_rows()


def shown(key, r):
    # like the screen: the DX Call cell isn't a plain value
    return {"dx_cq": getattr(r.spot, "dx_cq", None)}.get(key)


def calls(rs, key, desc=False):
    return [r.spot.dx_call for r in sorting.sort_rows(rs, key, desc, shown)]


def test_click_cycles_up_down_then_off():
    st = (None, False)
    seen = []
    for _ in range(3):
        st = sorting.next_state(*st, "freq")
        seen.append(st)
    assert seen == [("freq", False), ("freq", True), (None, False)]
    assert sorting.next_state("freq", True, "deg") == ("deg", False)


def test_frequency_both_ways_and_unsorted_is_newest_first():
    rs = rows([("JA1AA", 14025), ("DL1AA", 7025), ("VK2AA", 28025)])
    assert calls(rs, None) == ["VK2AA", "DL1AA", "JA1AA"]
    assert calls(rs, "freq") == ["DL1AA", "JA1AA", "VK2AA"]
    assert calls(rs, "freq", True) == ["VK2AA", "JA1AA", "DL1AA"]


def test_band_in_frequency_order_and_calls_alphabetical():
    rs = rows([("JA1AA", 14025), ("DL1AA", 1825), ("VK2AA", 50313)])
    assert calls(rs, "band") == ["DL1AA", "JA1AA", "VK2AA"]  # 160m, 20m, 6m
    assert calls(rs, "dx_call", True) == ["VK2AA", "JA1AA", "DL1AA"]


def test_blanks_last_in_both_directions():
    rs = rows([("JA1AA", 14025), ("DL1AA", 7025), ("W1AW", 14025)])
    km = {"JA1AA": 10000.0, "DL1AA": 7500.0, "W1AW": None}  # W1AW: no grid, so no distance
    for r in rs:
        r.km = km[r.spot.dx_call]
    assert calls(rs, "dist")[-1] == "W1AW"
    assert calls(rs, "dist", True)[-1] == "W1AW"
    assert calls(rs, "dist")[:2] == ["DL1AA", "JA1AA"]
