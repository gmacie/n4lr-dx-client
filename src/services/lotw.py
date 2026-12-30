"""LoTW report download.

SECURITY: LoTW takes the password as a URL parameter. That URL is never
printed, logged, or put into an exception message here. The old app
printed it to the console; don't bring that back.

Three downloads keep the logbook current:
  * the DXCC award record (qslcards.php): every credit granted, from QSL
    cards and LoTW. This is what LoTW's DXCC page counts.
  * confirmations (qso_qsl=yes), incremental via qso_qslsince
  * all uploaded QSOs (qso_qsl=no), incremental via qso_qsorxsince;
    this is what "worked" and DX Marathon come from
The Logbook stores the LoTW bookmarks so the next sync only fetches what's new.
"""

from __future__ import annotations

import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from engine.logbook import Logbook

log = logging.getLogger(__name__)

REPORT_URL = "https://lotw.arrl.org/lotwuser/lotwreport.adi"
CREDITS_URL = "https://lotw.arrl.org/lotwuser/logbook/qslcards.php"

# LoTW quirk: with no "since" date it does NOT send everything; it sends only
# what's new since the last download *by any program*. So always send a date.
BEGINNING = "1900-01-01"
USER_AGENT = "N4LR-DX-Client"

Progress = Callable[[str], None]


class LotwError(Exception):
    """Safe to show the user: never contains the URL or password."""


@dataclass(frozen=True)
class DxccAccount:
    id: int  # LoTW's ac_acct
    entity: int
    callsign: str
    entity_name: str


class DxccAccountChoice(LotwError):
    """The login has several DXCC award accounts and LoTW wants to know which."""

    def __init__(self, accounts: list[DxccAccount]):
        self.accounts = accounts
        listing = ", ".join(f"{a.id} = {a.callsign}" for a in accounts)
        super().__init__(f"Your LoTW login has {len(accounts)} DXCC award accounts ({listing}); pick one")


_ACCOUNT_ROW = re.compile(r"^\s*(\d+)\s+(\d+)\s+\(([A-Z0-9/]+)\s+-\s+(.+?)\)\s*$", re.MULTILINE)


def parse_dxcc_accounts(text: str) -> list[DxccAccount]:
    """The account table LoTW prints when it needs ac_acct."""
    return [DxccAccount(int(a), int(e), c.upper(), n.strip()) for a, e, c, n in _ACCOUNT_ROW.findall(text)]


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
    if confirmed_only:
        params["qso_qslsince"] = qsl_since or BEGINNING
    else:
        params["qso_qsorxsince"] = qso_rx_since or BEGINNING
    if start_date:
        params["qso_startdate"] = start_date
    if band:
        params["qso_band"] = band

    what = "confirmations" if confirmed_only else "QSOs"
    since = qsl_since if confirmed_only else qso_rx_since
    log.info("LoTW: downloading %s%s", what, f" since {since}" if since else " (full)")
    if progress:
        progress(f"Downloading LoTW {what}... (LoTW builds the report first: "
                 f"{'over an hour' if not since else 'a few minutes'} for a big log)")

    text = _download(REPORT_URL, params, what, timeout, progress, opener)
    if "<eoh>" not in text[:5000].lower():
        _raise_not_adif(text)
    log.info("LoTW: got %d bytes", len(text))
    return text


def fetch_dxcc_credits(
    username: str,
    password: str,
    *,
    account_id: int | None = None,
    entity: int | None = None,
    save_to: str | Path | None = None,
    timeout: float = 300,
    progress: Progress | None = None,
    opener: Callable = urllib.request.urlopen,
) -> str:
    """Your whole DXCC award record, paper and LoTW credits."""
    if not username or not password:
        raise LotwError("LoTW username and password are needed")
    params = {"login": username, "password": password}
    if account_id:
        params["ac_acct"] = str(account_id)
    elif entity:
        params["entity"] = str(entity)
    log.info("LoTW: downloading DXCC credits")
    if progress:
        progress("Downloading DXCC credits...")
    text = _download(CREDITS_URL, params, "DXCC credits", timeout, progress, opener)
    if save_to:
        try:  # keep a copy for troubleshooting (it's your data, stored outside the repo)
            Path(save_to).write_text(text, encoding="utf-8")
        except OSError:
            pass
    head = text.split("<eoh>", 1)[0] if "<eoh>" in text else text[:5000]
    if "multiple" in head.lower() and "award account" in head.lower():
        accounts = parse_dxcc_accounts(head)
        if accounts:
            raise DxccAccountChoice(accounts)
    if "<eoh>" not in text[:5000].lower():
        _raise_not_adif(text)
    if "failed to retrieve" in head.lower():
        raise LotwError("LoTW couldn't find that DXCC award account")
    expected = _numrec(text)
    got = len(re.findall(r"<eor>", text, re.IGNORECASE))
    if expected is not None and got < expected:
        raise LotwError(f"DXCC credits download was cut off ({got} of {expected} records), try again")
    if got == 0:
        # Normal for anyone with no DXCC award account on LoTW (never applied
        # for DXCC through LoTW): the QSL and QSO reports still work.
        log.info("LoTW: no DXCC award credits on this login")
        return text
    log.info("LoTW: got %d bytes of DXCC credits", len(text))
    return text


def _numrec(text: str) -> int | None:
    m = re.search(r"<APP_LoTW_NUMREC:\d+>\s*(\d+)", text[:5000], re.IGNORECASE)
    return int(m.group(1)) if m else None


def _raise_not_adif(text: str):
    head = text[:2000].lower()
    if "password" in head or "<html" in head:
        raise LotwError("LoTW login failed: check username and password")
    raise LotwError("LoTW sent something that isn't a report")


# LoTW often answers "busy" under load; these are worth waiting out.
RETRY_CODES = {502, 503, 504}
RETRY_WAITS = (30, 60, 120)  # seconds between attempts


class LotwCancelled(LotwError):
    """The user pressed Cancel. Raised by the caller's progress callback, which
    is called every second while waiting for a busy LoTW (and between steps)."""


def _wait_busy(code: int, wait: int, attempt: int, progress) -> None:
    """Wait out a busy LoTW a second at a time, saying how long is left, so the
    window counts down and Cancel (raised from progress) stops it at once."""
    tries = len(RETRY_WAITS) + 1
    for left in range(wait, 0, -1):
        if progress:
            progress(f"LoTW is busy (HTTP {code}). Try {attempt + 2} of {tries} in {left} seconds...")
        time.sleep(1)  # looked up at call time, so tests can stub it


def _download(url, params, what, timeout, progress, opener) -> str:
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": USER_AGENT})
    for attempt in range(len(RETRY_WAITS) + 1):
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
            return b"".join(chunks).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code in RETRY_CODES and attempt < len(RETRY_WAITS):
                wait = RETRY_WAITS[attempt]
                log.warning("LoTW busy (HTTP %s), retrying in %ss", e.code, wait)
                _wait_busy(e.code, wait, attempt, progress)
                continue
            if e.code in RETRY_CODES:
                raise LotwError(f"LoTW is busy (HTTP {e.code}) and still busy after "
                                f"{len(RETRY_WAITS)} retries, try again later") from None
            raise LotwError(f"LoTW returned HTTP {e.code}") from None
        except urllib.error.URLError as e:
            log.warning("LoTW unreachable: %s", e.reason)  # details in the log, short message on screen
            raise LotwError("can't reach LoTW; check the internet connection and try again") from None
        except TimeoutError:
            raise LotwError("LoTW took too long to answer, try again later") from None
    raise AssertionError("unreachable")  # pragma: no cover


def sync_logbook(
    logbook: Logbook,
    username: str,
    password: str,
    *,
    owncall: str | None = None,
    progress: Progress | None = None,
    opener: Callable = urllib.request.urlopen,
    save_credits_to: str | Path | None = None,
    dxcc_account_id: int | None = None,
    on_stage: Callable[[str], None] | None = None,
    include_qsos: bool = False,
    on_download: Callable[[str, str], None] | None = None,
) -> dict:
    """Bring the logbook up to date from LoTW. Returns record counts.

    Order: DXCC credits, then QSLs (confirmations), then (only with
    include_qsos) all QSOs: slow for a big log, and only needed to tell a
    never-worked entity from a worked-but-unconfirmed one. on_stage(name) is called after each, so the caller can
    save: the confirmations are usable early, and a sync stopped part way
    carries on from there next time (each report remembers how far it got).

    If the login has several DXCC award accounts, the one whose callsign is
    `owncall` is picked (and remembered in the logbook). If none or several
    match, DxccAccountChoice is raised so the caller can ask.

    on_download(kind, text) is called with each download as it arrives
    ("credits", "confirmations", "qsos"), before it's added, so the caller
    can keep the file."""

    def got(kind: str, text: str) -> None:
        if on_download:
            try:
                on_download(kind, text)
            except Exception:  # noqa: BLE001 (keeping a copy must never stop the sync)
                log.exception("LoTW: couldn't keep the %s download", kind)

    steps = 3 if include_qsos else 2
    outer = progress

    def stepper(n: int, what: str):
        if outer is None:
            return None
        return lambda msg: outer(f"Step {n} of {steps} ({what}): {msg}")

    acct = dxcc_account_id or logbook.dxcc_account_id
    progress = stepper(1, "DXCC credits")
    kw = dict(save_to=save_credits_to, progress=progress, opener=opener)
    try:
        credits = fetch_dxcc_credits(username, password, account_id=acct, **kw)
    except DxccAccountChoice as choice:
        mine = [a for a in choice.accounts if owncall and a.callsign == owncall.upper()]
        if len(mine) != 1:
            raise
        acct = mine[0].id
        if progress:
            progress(f"Using DXCC award account {acct} ({mine[0].callsign})")
        credits = fetch_dxcc_credits(username, password, account_id=acct, **kw)
    if acct:
        logbook.dxcc_account_id = acct
    got("credits", credits)
    n_credits = logbook.add_dxcc_credits_adif(credits)  # also learns your DXCC entity
    log.info("LoTW: added %d DXCC credits", n_credits)
    if n_credits == 0 and progress:
        progress("No DXCC award credits on LoTW (no DXCC account there?); using your LoTW QSLs instead")
    from datetime import datetime, timezone  # noqa: PLC0415

    def stage(name: str) -> None:
        logbook.last_sync = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        if on_stage:
            on_stage(name)
        log.info("LoTW: %s step done and saved", name)

    stage("credits")

    qsls = fetch_report(
        username, password, confirmed_only=True, owncall=owncall,
        qsl_since=logbook.lotw_last_qsl, progress=stepper(2, "confirmations"), opener=opener,
    )
    got("confirmations", qsls)
    n_qsls = logbook.add_lotw_adif(qsls)
    log.info("LoTW: added %d confirmations", n_qsls)
    stage("qsls")

    n_qsos = 0
    if include_qsos:
        qsos = fetch_report(
            username, password, confirmed_only=False, owncall=owncall,
            qso_rx_since=logbook.lotw_last_qso_rx, progress=stepper(3, "all QSOs"), opener=opener,
        )
        got("qsos", qsos)
        n_qsos = logbook.add_lotw_adif(qsos)
        log.info("LoTW: added %d QSOs", n_qsos)
        stage("qsos")

    progress = outer
    if progress:
        st = logbook.stats()
        progress(f"LoTW up to date: {st['dxcc_confirmed']} DXCC, {st['challenge_slots']} Challenge slots")
    return {"credits": n_credits, "qsos": n_qsos, "qsls": n_qsls}
