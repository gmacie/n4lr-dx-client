import io
from datetime import date, datetime, timedelta, timezone

import pytest

from services import solar
from services.sun import countdown, grid_to_latlon, sun_times

CST = timezone(timedelta(hours=-6), "CST")


def test_grid_centre():
    assert grid_to_latlon("EM50") == (30.5, -89.0)
    lat, lon = grid_to_latlon("FN31pr")
    assert 41.7 < lat < 41.8 and -72.8 < lon < -72.6  # W1AW
    for bad in ("", "EM5", "ZZ00", "EM50zz", "12AB"):
        with pytest.raises(ValueError):
            grid_to_latlon(bad)


def test_em50_december_times():
    t = sun_times("EM50", date(2026, 12, 1), CST)
    # South Mississippi on Dec 1: sunrise about 6:35-6:45, sunset about 4:55
    assert (6, 30) <= (t.sunrise.hour, t.sunrise.minute) <= (6, 50)
    assert (16, 45) <= (t.sunset.hour, t.sunset.minute) <= (17, 0)


@pytest.mark.parametrize(
    "hh,mm,starts",
    [(4, 0, "Sunrise in"), (9, 0, "Sunrise +"), (15, 0, "Sunset in"), (20, 8, "Sunset +"),
     (22, 0, "Sunset +"), (2, 0, "Sunrise in")],
)
def test_countdown_text(hh, mm, starts):
    _, note = countdown("EM50", datetime(2026, 12, 1, hh, mm, tzinfo=CST))
    assert note.startswith(starts)


def test_countdown_after_sunset_matches_old_app_style():
    t = sun_times("EM50", date(2026, 12, 1), CST)
    _, note = countdown("EM50", t.sunset + timedelta(hours=3, minutes=12))
    assert note == "Sunset +3h 12m"
    _, note = countdown("EM50", t.sunset - timedelta(minutes=45))
    assert note == "Sunset in 45m"


FEED = """<?xml version="1.0" encoding="utf-8"?>
<solar><solardata>
<source url="http://www.hamqsl.com/solar.html">N0NBH</source>
<updated> 02 Dec 2026 0130 GMT</updated>
<solarflux>108</solarflux><aindex> 3</aindex><kindex>1</kindex>
<sunspots>94</sunspots><xray>B6.3</xray>
</solardata></solar>"""


def test_parse_feed():
    s = solar.parse(FEED)
    assert (s.sfi, s.a, s.k, s.sunspots) == ("108", "3", "1", "94")
    assert s.line() == "SFI:108 A:3 K:1"
    assert s.updated == "02 Dec 2026 0130 GMT"


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_fetch_ok_and_failures():
    assert solar.fetch(opener=lambda r, timeout: Resp(FEED.encode())).sfi == "108"

    def down(*a, **k):
        raise OSError("no network")

    assert solar.fetch(opener=down) is None
    assert solar.fetch(opener=lambda r, timeout: Resp(b"<html>maintenance</html>")) is None
    assert solar.fetch(opener=lambda r, timeout: Resp(b"not xml at all <")) is None


# ------------------------------------------------------------ bearing / distance

@pytest.mark.parametrize("grid,deg,miles", [  # VE7CC's own numbers, from N4LR's screen
    ("OH29", 324, 10836), ("JM06", 58, 5001), ("AG28", 250, 6751), ("OL62", 336, 8540),
    ("ML34", 26, 8339), ("OK30", 337, 9457), ("OJ06", 344, 9840), ("OK21", 341, 9434)])
def test_bearing_distance_matches_ve7cc(grid, deg, miles):
    from engine.geo import KM_PER_MILE, bearing_distance, grid_to_latlon

    b, km = bearing_distance(*grid_to_latlon("EM50"), *grid_to_latlon(grid))
    assert abs((b - deg + 180) % 360 - 180) <= 1.5
    assert abs(km / KM_PER_MILE - miles) / miles < 0.01


def test_bearing_basics():
    from engine.geo import bearing_distance

    assert bearing_distance(0, 0, 10, 0)[0] == pytest.approx(0)  # due north
    assert bearing_distance(0, 0, 0, 10)[0] == pytest.approx(90)
    assert bearing_distance(10, 10, 10, 10)[1] == 0


def test_countdown_is_to_the_nearest_event():
    t = sun_times("EM50", date(2026, 12, 1), CST)
    _, note = countdown("EM50", t.sunrise + timedelta(hours=2, minutes=5))
    assert note == "Sunrise +2h 05m"  # morning: still counting from sunrise
    _, note = countdown("EM50", t.sunset - timedelta(hours=2))
    assert note == "Sunset in 2h 00m"
    mid = t.sunset + (sun_times("EM50", date(2026, 12, 2), CST).sunrise - t.sunset) * 0.6
    _, note = countdown("EM50", mid)
    assert note.startswith("Sunrise in")  # late night: next sunrise is nearer
