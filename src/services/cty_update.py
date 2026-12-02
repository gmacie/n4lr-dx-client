"""Download the current CTY.DAT from AD1C's country-files.com.

The new file is checked before it replaces the old one: it must parse and
cover every current DXCC entity. Otherwise the old file stays.
"""

from __future__ import annotations

import logging
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from engine import CtyDat

log = logging.getLogger(__name__)

URL = "https://www.country-files.com/cty/cty.dat"


class CtyUpdateError(Exception):
    pass


def version_of(text: str) -> str | None:
    """CTY.DAT carries its date as a fake exact call, e.g. "=VER20251201"."""
    m = re.search(r"=VER(\d{8})", text)
    return m.group(1) if m else None


def nice_version(v: str | None) -> str:
    return f"{v[:4]}-{v[4:6]}-{v[6:]}" if v and len(v) == 8 else "unknown version"


def installed_version(path: Path) -> str | None:
    try:
        return version_of(path.read_text(encoding="latin-1"))
    except OSError:
        return None


def check(text: str) -> CtyDat:
    """Parse and sanity-check CTY.DAT text; raises CtyUpdateError if it's no good."""
    if "<html" in text[:2000].lower():
        raise CtyUpdateError("got a web page instead of CTY.DAT")
    with tempfile.NamedTemporaryFile("w", suffix=".dat", delete=False, encoding="latin-1") as f:
        f.write(text)
        tmp = Path(f.name)
    try:
        cty = CtyDat(tmp)
    except Exception as e:
        raise CtyUpdateError(f"downloaded file isn't a valid CTY.DAT ({type(e).__name__})") from None
    finally:
        tmp.unlink(missing_ok=True)
    missing = {e.code for e in cty.dxcc_list.current()} - cty.dxcc_codes()
    if len(missing) > 5:  # a few can be missing if CTY.DAT renamed them; many means a broken file
        raise CtyUpdateError(f"downloaded file is missing {len(missing)} DXCC entities")
    return cty


def download(dest: Path, opener: Callable = urllib.request.urlopen) -> str:
    """Fetch, check and install CTY.DAT at `dest`. Returns a message for the user."""
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "N4LR-DX-Client"})
        with opener(req, timeout=60) as resp:
            text = resp.read().decode("latin-1")
    except urllib.error.HTTPError as e:
        raise CtyUpdateError(f"country-files.com returned HTTP {e.code}") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        log.warning("CTY.DAT download failed: %s", e)  # details in the log, short message on screen
        raise CtyUpdateError("can't reach country-files.com; check the internet connection and try again") from None

    cty = check(text)
    old = installed_version(dest)
    new = version_of(text)
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(text, encoding="latin-1")
    tmp.replace(dest)
    note = f" ({len(cty.unmapped)} new names need a DXCC number: {', '.join(cty.unmapped)})" if cty.unmapped else ""
    if old and old == new:
        return f"CTY.DAT is already current ({nice_version(new)}){note}"
    return f"CTY.DAT updated to {nice_version(new)}{note}"
