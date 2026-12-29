import gzip
import io
import os
import time
from datetime import date

from services.lotw_users import LotwUsers

CSV = "CALL,DATE,TIME\nN4LR,2026-11-30,12:00:00\nEY7BP,2025-01-01,00:00:00\nDL1ABC,2026-10-01,08:00:00\n"
TODAY = date(2026, 12, 1)


def test_status():
    u = LotwUsers()
    assert u.parse(CSV) == 3
    assert u.status("n4lr", TODAY) == "active"
    assert u.status("EY7BP", TODAY) == "stale"
    assert u.status("W1AW", TODAY) is None
    assert u.status("DL1ABC/P", TODAY) == "active"  # portable falls back to base call
    assert u.age_days("N4LR", TODAY) == 1


class Resp(io.BytesIO):
    def __init__(self, body: bytes, headers: dict | None = None):
        super().__init__(body)
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def big_csv(n=1500):
    return "CALL,DATE,TIME\n" + "".join(f"K{i}AA,2026-11-01,00:00:00\n" for i in range(n))


def test_download_and_cache(tmp_path):
    cache = tmp_path / "lotw.csv"
    u = LotwUsers()
    msg = u.load_or_refresh(cache, opener=lambda req, timeout: Resp(big_csv().encode()))
    assert "downloaded" in msg and cache.exists() and len(u) == 1500

    # fresh cache: no download attempted
    def boom(*a, **k):
        raise AssertionError("should not download")

    u2 = LotwUsers()
    assert "cached" in u2.load_or_refresh(cache, opener=boom)


def test_failed_download_keeps_old_cache(tmp_path):
    cache = tmp_path / "lotw.csv"
    cache.write_text(big_csv())
    old = time.time() - 30 * 86400
    os.utime(cache, (old, old))

    def fail(*a, **k):
        raise OSError("no network")

    u = LotwUsers()
    assert "cached" in u.load_or_refresh(cache, opener=fail) and len(u) == 1500
    assert LotwUsers().load_or_refresh(tmp_path / "none.csv", opener=fail) == "LoTW users: not available"


def test_asks_for_gzip_and_unpacks_it(tmp_path):
    cache = tmp_path / "lotw.csv"
    seen = {}

    def opener(req, timeout):
        seen["accept"] = req.get_header("Accept-encoding")
        return Resp(gzip.compress(big_csv().encode()), {"Content-Encoding": "gzip"})

    u = LotwUsers()
    assert "downloaded" in u.load_or_refresh(cache, opener=opener) and len(u) == 1500
    assert seen["accept"] == "gzip"
    assert cache.read_text(encoding="utf-8") == big_csv()  # the cache holds the plain list


def test_plain_answer_still_works(tmp_path):
    # a server (or a proxy) may ignore Accept-Encoding and send the list as it is
    u = LotwUsers()
    assert "downloaded" in u.load_or_refresh(tmp_path / "lotw.csv", opener=lambda req, timeout: Resp(big_csv().encode()))
    assert len(u) == 1500


def test_broken_gzip_keeps_old_cache(tmp_path):
    cache = tmp_path / "lotw.csv"
    cache.write_text(big_csv(1200))
    old = time.time() - 30 * 86400
    os.utime(cache, (old, old))
    whole = gzip.compress(big_csv().encode())
    for body in (whole[: len(whole) // 2], b"not gzip at all"):  # cut short, and not gzip
        u = LotwUsers()
        msg = u.load_or_refresh(cache, opener=lambda req, timeout, b=body: Resp(b, {"Content-Encoding": "gzip"}))
        assert "cached" in msg and len(u) == 1200
