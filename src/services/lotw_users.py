"""Which callsigns use LoTW, and how recently they uploaded.

Source: ARRL's public lotw-user-activity.csv (CALL,DATE,TIME per line).
Cached in the app data folder and refreshed weekly. The spot table shows
a green "+" for an upload within 90 days and an orange "+" for older.

The download asks for gzip: the list is about 6.4 MB plain and 2.2 MB
compressed, and LoTW's web server sends the smaller one to any client that
says it accepts it.
"""

from __future__ import annotations

import gzip
import logging
import time
import urllib.error
import urllib.request
import zlib
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

URL = "https://lotw.arrl.org/lotw-user-activity.csv"
REFRESH_DAYS = 7
ACTIVE_DAYS = 90


class LotwUsers:
    def __init__(self) -> None:
        self._last: dict[str, date] = {}

    def __len__(self) -> int:
        return len(self._last)

    def parse(self, text: str) -> int:
        users: dict[str, date] = {}
        for line in text.splitlines():
            parts = line.strip().split(",")
            if len(parts) < 2:
                continue
            try:
                d = date.fromisoformat(parts[1].strip())
            except ValueError:
                continue  # header or junk
            users[parts[0].strip().upper()] = d
        self._last = users
        return len(users)

    def age_days(self, call: str, today: date | None = None) -> int | None:
        d = self._last.get(call.upper())
        if d is None:
            # "DL1ABC/P" -> try the base call
            base = max(call.upper().split("/"), key=len)
            d = self._last.get(base)
        if d is None:
            return None
        return ((today or datetime.now(timezone.utc).date()) - d).days

    def status(self, call: str, today: date | None = None) -> str | None:
        """"active" (≤ 90 days), "stale" (older) or None (not a LoTW user)."""
        age = self.age_days(call, today)
        if age is None:
            return None
        return "active" if age <= ACTIVE_DAYS else "stale"

    # ---------------------------------------------------------------- cache

    def load_or_refresh(self, cache: Path, opener: Callable = urllib.request.urlopen, force: bool = False) -> str:
        """Use the cached file; download a new one if it's older than a week.
        Never raises: a failed download keeps whatever cache there is."""
        fresh = cache.exists() and (time.time() - cache.stat().st_mtime) < REFRESH_DAYS * 86400
        if force or not fresh:
            try:
                req = urllib.request.Request(URL, headers={"User-Agent": "N4LR-DX-Client"})
                req.add_header("Accept-Encoding", "gzip")  # about a third of the size
                with opener(req, timeout=60) as resp:
                    body = resp.read()
                    encoding = getattr(resp, "headers", None) and resp.headers.get("Content-Encoding")
                if encoding and "gzip" in encoding.lower():
                    body = gzip.decompress(body)
                text = body.decode("utf-8", errors="replace")
                if self.parse(text) > 1000:  # sanity: the real list has ~200k
                    tmp = cache.with_suffix(".tmp")
                    tmp.write_text(text, encoding="utf-8")
                    tmp.replace(cache)
                    return f"LoTW users: {len(self):,} (downloaded)"
                log.warning("LoTW user list looked wrong, keeping cache")
            except (urllib.error.URLError, OSError, TimeoutError, EOFError, zlib.error) as e:
                log.warning("LoTW user list download failed: %s", e)
        if cache.exists():
            self.parse(cache.read_text(encoding="utf-8", errors="replace"))
            return f"LoTW users: {len(self):,} (cached)"
        return "LoTW users: not available"
