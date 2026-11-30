"""LoTW report download.

SECURITY: LoTW takes the password as a URL parameter. That URL is never
printed, logged, or put into an exception message here. The old app
printed it to the console; don't bring that back.

Two downloads keep the logbook current:
  * confirmations (qso_qsl=yes), incremental via qso_qslsince
  * all uploaded QSOs (qso_qsl=no), incremental via qso_qsorxsince;
    this is what "worked" and DX Marathon come from
The Logbook stores the LoTW bookmarks so the next sync only fetches what's new.
"""

from __future__ import annotations

import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from engine.logbook import Logbook

log = logging.getLogger(__name__)

REPORT_URL = "https://lotw.arrl.org/lotwuser/lotwreport.adi"
USER_AGENT = "N4LR-DX-Client"

Progress = Callable[[str], None]


class LotwError(Exception):
    """Safe to show the user: never contains the URL or password."""


def fetch_report(
    username: str,
    password: str,
    *,
    confirmed_only: bool = True,
    owncall: str | None = None,
    qsl_since: str | None = None,
    qso_rx_since: str | None = None,
    start_date: str | None = None,
    band: str | None = None,
    timeout: float = 300,
    progress: Progress | None = None,
    opener: Callable = urllib.request.urlopen,
) -> str:
    if not username or not password:
        raise LotwError("LoTW username and password are needed")

    params = {
        "login": username,
        "password": password,
        "qso_query": "1",
        "qso_qsl": "yes" if confirmed_only else "no",
        "qso_qsldetail": "yes",
        "qso_mydetail": "yes",
    }
    if owncall:
        params["qso_owncall"] = owncall.upper()
    if qsl_since and confirmed_only:
        params["qso_qslsince"] = qsl_since
    if qso_rx_since and not confirmed_only:
        params["qso_qsorxsince"] = qso_rx_since
    if start_date:
        params["qso_startdate"] = start_date
    if band:
        params["qso_band"] = band

    what = "confirmations" if confirmed_only else "QSOs"
    since = qsl_since if confirmed_only else qso_rx_since
    log.info("LoTW: downloading %s%s", what, f" since {since}" if since else " (full)")
    if progress:
        progress(f"Downloading LoTW {what}...")

    req = urllib.request.Request(
        REPORT_URL + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": USER_AGENT},
    )
    try:
        with opener(req, timeout=timeout) as resp:
            chunks, total, next_note = [], 0, 1 << 20
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
                if progress and total >= next_note:
                    progress(f"Downloading LoTW {what}... {total / 1048576:.1f} MB")
                    next_note += 1 << 20
    except urllib.error.HTTPError as e:
        raise LotwError(f"LoTW returned HTTP {e.code}") from None
    except urllib.error.URLError as e:
        raise LotwError(f"Can't reach LoTW ({e.reason})") from None
    except TimeoutError:
        raise LotwError("LoTW took too long to answer, try again later") from None

    text = b"".join(chunks).decode("utf-8", errors="replace")
    head = text[:2000].lower()
    if "<eoh>" not in head:
        if "password" in head or "<html" in head:
            raise LotwError("LoTW login failed: check username and password")
        raise LotwError("LoTW sent something that isn't a report")
    log.info("LoTW: got %d bytes", len(text))
    return text


def sync_logbook(
    logbook: Logbook,
    username: str,
    password: str,
    *,
    owncall: str | None = None,
    progress: Progress | None = None,
    opener: Callable = urllib.request.urlopen,
) -> dict:
    """Bring the logbook up to date from LoTW. Returns record counts."""
    qsos = fetch_report(
        username, password, confirmed_only=False, owncall=owncall,
        qso_rx_since=logbook.lotw_last_qso_rx, progress=progress, opener=opener,
    )
    n_qsos = logbook.add_lotw_adif(qsos)

    qsls = fetch_report(
        username, password, confirmed_only=True, owncall=owncall,
        qsl_since=logbook.lotw_last_qsl, progress=progress, opener=opener,
    )
    n_qsls = logbook.add_lotw_adif(qsls)

    if progress:
        st = logbook.stats()
        progress(f"LoTW up to date: {st['dxcc_confirmed']}/{st['dxcc_total']} DXCC, "
                 f"{st['challenge_slots']} Challenge slots")
    return {"qsos": n_qsos, "qsls": n_qsls}
