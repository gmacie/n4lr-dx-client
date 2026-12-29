"""Download the current CTY.DAT from AD1C's country-files.com, or load one
you saved yourself (Settings > Data > Load from file...: for when the site
sends a "check you're human" page instead, which happens behind some VPNs).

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
from version import USER_AGENT

log = logging.getLogger(__name__)

URL = "https://www.country-files.com/cty/cty.dat"

# shown when country-files.com answers with a web page (a bot check, often
# because of a VPN) instead of the file
WEB_PAGE = ("country-files.com sent a \"check you're human\" web page instead of the file "
            "(common with a VPN). Turn the VPN off for the update, or download cty.dat in your "
            "browser and use Load from file...")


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


def is_web_page(text: str) -> bool:
    head = text[:2000].lower()
    return "<html" in head or "<!doctype html" in head


def check(text: str, web_page_msg: str = WEB_PAGE) -> CtyDat:
    """Parse and sanity-check CTY.DAT text; raises CtyUpdateError if it's no good."""
    if is_web_page(text):
        raise CtyUpdateError(web_page_msg)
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
        req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
        with opener(req, timeout=60) as resp:
            text = resp.read().decode("latin-1")
    except urllib.error.HTTPError as e:
        raise CtyUpdateError(f"country-files.com returned HTTP {e.code}") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        log.warning("CTY.DAT download failed: %s", e)  # details in the log, short message on screen
        raise CtyUpdateError("can't reach country-files.com; check the internet connection and try again") from None

    if is_web_page(text):
        log.warning("CTY.DAT download got a web page: %r", _page_title(text))
    return install(text, dest)


def load_file(src: Path, dest: Path) -> str:
    """Check and install a CTY.DAT you saved yourself. Returns a message."""
    try:
        text = Path(src).read_bytes().decode("latin-1")
    except OSError as e:
        raise CtyUpdateError(f"can't read {src} ({e.strerror or e})") from None
    return install(text, dest, web_page_msg="that file is a web page, not CTY.DAT: "
                                            "save the file itself (cty.dat), not the page")


def _page_title(text: str) -> str:
    m = re.search(r"<title>(.*?)</title>", text[:5000], re.I | re.S)
    return m.group(1).strip()[:120] if m else text[:120]


def install(text: str, dest: Path, web_page_msg: str = WEB_PAGE) -> str:
    """Check CTY.DAT text and put it at `dest` (the old file stays if it's no good)."""
    cty = check(text, web_page_msg)
    old = installed_version(dest)
    new = version_of(text)
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(text, encoding="latin-1")
    tmp.replace(dest)
    note = f" ({len(cty.unmapped)} new names need a DXCC number: {', '.join(cty.unmapped)})" if cty.unmapped else ""
    if old and old == new:
        return f"CTY.DAT is already current ({nice_version(new)}){note}"
    return f"CTY.DAT updated to {nice_version(new)}{note}"
