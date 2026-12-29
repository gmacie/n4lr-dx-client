"""Solar data (SFI, A, K, sunspot number) from N0NBH's hamqsl.com feed,
for the status bar. The app fetches it once an hour."""

from __future__ import annotations

import logging
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Callable

from version import USER_AGENT

log = logging.getLogger(__name__)

URL = "https://www.hamqsl.com/solarxml.php"


@dataclass(frozen=True)
class Solar:
    sfi: str
    a: str
    k: str
    sunspots: str
    updated: str  # as N0NBH reports it, e.g. "01 Dec 2026 2130 GMT"

    def line(self) -> str:
        return f"SFI:{self.sfi} A:{self.a} K:{self.k}"


def parse(xml_text: str) -> Solar:
    root = ET.fromstring(xml_text)
    sd = root.find("solardata")
    if sd is None:
        raise ValueError("no <solardata> in feed")

    def val(tag: str) -> str:
        v = (sd.findtext(tag) or "").strip()
        return v if v else "—"

    return Solar(sfi=val("solarflux"), a=val("aindex"), k=val("kindex"),
                 sunspots=val("sunspots"), updated=val("updated"))


def fetch(opener: Callable = urllib.request.urlopen, timeout: float = 15) -> Solar | None:
    """None on any failure: the status bar just keeps the last values."""
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
        with opener(req, timeout=timeout) as resp:
            return parse(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, OSError, TimeoutError, ET.ParseError, ValueError) as e:
        log.warning("solar data fetch failed: %s", e)
        return None
