from app.entity_search import find_goto

ROWS = [("Burkina Faso", "XT", set()), ("Burundi", "9U", set()), ("Mali", "TZ", set()), ("Myanmar", "XZ", set())]


def test_goto():
    assert find_goto(ROWS, "xt") == 0
    assert find_goto(ROWS, "X") == 0  # first prefix starting with X
    assert find_goto(ROWS, "xz") == 3
    assert find_goto(ROWS, "mya") == 3  # a country name
    assert find_goto(ROWS, "rundi") == 1  # part of a name
    assert find_goto(ROWS, "qq") is None
    assert find_goto(ROWS, "  ") is None
