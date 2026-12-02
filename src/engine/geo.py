"""Grid squares, bearings and distances.

Short-path great-circle bearing and distance, the same as VE7CC's Deg and
mile columns (checked against it: within 1 degree and about 0.5%).
"""

from __future__ import annotations

import math

EARTH_KM = 6371.0088
KM_PER_MILE = 1.609344


def grid_to_latlon(grid: str) -> tuple[float, float]:
    """Maidenhead grid (4 or 6 chars) -> (lat, lon) of its centre."""
    g = grid.strip().upper()
    if len(g) not in (4, 6) or not (g[0:2].isalpha() and g[2:4].isdigit()) or not ("A" <= g[0] <= "R"
                                                                                     and "A" <= g[1] <= "R"):
        raise ValueError(f"not a grid square: {grid!r}")
    lon = (ord(g[0]) - 65) * 20 - 180 + int(g[2]) * 2
    lat = (ord(g[1]) - 65) * 10 - 90 + int(g[3])
    if len(g) == 6:
        if not ("A" <= g[4] <= "X" and "A" <= g[5] <= "X"):
            raise ValueError(f"not a grid square: {grid!r}")
        lon += (ord(g[4]) - 65) * (2 / 24) + (1 / 24)
        lat += (ord(g[5]) - 65) * (1 / 24) + (1 / 48)
    else:
        lon += 1.0
        lat += 0.5
    return lat, lon


def bearing_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Short-path (bearing in degrees 0-360, distance in km) from point 1 to point 2."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    brg = (math.degrees(math.atan2(y, x)) + 360) % 360
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return brg, 2 * EARTH_KM * math.asin(min(1.0, math.sqrt(a)))
