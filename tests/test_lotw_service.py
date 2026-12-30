"""LoTW download, with the network faked out."""

import io
import logging
import urllib.error

import pytest

from engine import Logbook
from services import credentials
from services.lotw import (
    DxccAccountChoice,
    LotwError,
    fetch_dxcc_credits,
    fetch_report,
    parse_dxcc_accounts,
    sync_logbook,
)

SECRET = "hunter2-SECRET"

QSLS = (
    "ARRL Logbook of the World Status Report\n<APP_LoTW_LASTQSL:19>2026-08-15 21:30:28<eoh>\n"
    "<CALL:6>JA1ABC<BAND:3>20M<MODE:2>CW<DXCC:3>339<QSO_DATE:8>20260105<QSL_RCVD:1>Y<eor>\n"
)
QSOS = (
    "ARRL Logbook of the World Status Report\n<APP_LoTW_LASTQSORX:19>2026-08-16 10:00:00<eoh>\n"
    "<CALL:5>DL1XX<BAND:3>40M<MODE:3>FT8<DXCC:3>230<QSO_DATE:8>20260610<QSL_RCVD:1>N<eor>\n"
)
CREDITS = (
    "<ADIFVER:5>3.1.4<PROGRAMID:17>LoTW qslcards.php<APP_LoTW_DXCCRecord_Entity:3>291<eoh>\n"
    "<CALL:5>VP8PJ<QSO_DATE:8>19950101<BAND:3>17M<MODE:2>CW<DXCC:3>240"
    "<APP_LoTW_CREDIT_GRANTED:34>DXCC-M,DXCC-CW,DXCC-17,DXCC-CHAL<eor>\n"
    "<APP_LoTW_EOF:3>yes\n"
)
LOGIN_PAGE = "<html><body>Please enter your username and password</body></html>"


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class FakeOpener:
    def __init__(self, *bodies):
        self.bodies = list(bodies)
        self.urls = []

    def __call__(self, req, timeout=None):
        self.urls.append(req.full_url)
        body = self.bodies.pop(0)
        if isinstance(body, Exception):
            raise body
        return FakeResp(body.encode())


def test_fetch_ok():
    op = FakeOpener(QSLS)
    text = fetch_report("n4lr", SECRET, owncall="n4lr", qsl_since="2026-01-01", opener=op)
    assert "<eoh>" in text
    url = op.urls[0]
    assert "qso_qsl=yes" in url and "qso_owncall=N4LR" in url and "qso_qslsince=2026-01-01" in url


def test_no_since_means_from_the_beginning():
    # LoTW's own default is "since your last download", which is NOT everything
    op = FakeOpener(QSLS, QSOS)
    fetch_report("n4lr", SECRET, opener=op)
    fetch_report("n4lr", SECRET, confirmed_only=False, opener=op)
    assert "qso_qslsince=1900-01-01" in op.urls[0]
    assert "qso_qsorxsince=1900-01-01" in op.urls[1]


def test_credits_fetch_saves_copy(tmp_path):
    op = FakeOpener(CREDITS.replace("<APP_LoTW_EOF:3>yes", ""))  # no EOF marker is fine
    fetch_dxcc_credits("n4lr", SECRET, save_to=tmp_path / "c.adi", opener=op)
    assert "qslcards.php" in op.urls[0]
    assert (tmp_path / "c.adi").read_text().startswith("<ADIFVER")
    assert SECRET not in (tmp_path / "c.adi").read_text()


def test_credits_cut_off_by_record_count():
    short = CREDITS.replace("<eoh>", "<APP_LoTW_NUMREC:1>2<eoh>")  # says 2, has 1
    with pytest.raises(LotwError, match="1 of 2"):
        fetch_dxcc_credits("n4lr", SECRET, opener=FakeOpener(short))
    ok = CREDITS.replace("<eoh>", "<APP_LoTW_NUMREC:1>1<eoh>")
    fetch_dxcc_credits("n4lr", SECRET, opener=FakeOpener(ok))


def test_worked_query_uses_rx_since():
    op = FakeOpener(QSOS)
    fetch_report("n4lr", SECRET, confirmed_only=False, qso_rx_since="2026-02-02", qsl_since="ignored", opener=op)
    assert "qso_qsl=no" in op.urls[0] and "qso_qsorxsince=2026-02-02" in op.urls[0]
    assert "qso_qslsince" not in op.urls[0]


@pytest.mark.parametrize(
    "failure,expect",
    [
        (LOGIN_PAGE, "login failed"),
        ("something else entirely", "isn't a report"),
        (urllib.error.HTTPError("https://x/?password=" + SECRET, 500, "oops", {}, None), "HTTP 500"),
        (urllib.error.URLError("no route"), "can't reach"),
        (TimeoutError(), "too long"),
    ],
)
def test_errors_never_leak_password(failure, expect, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(LotwError) as ei:
        fetch_report("n4lr", SECRET, opener=FakeOpener(failure))
    assert expect in str(ei.value)
    assert SECRET not in str(ei.value)
    assert ei.value.__cause__ is None  # original exception (with URL) not chained
    assert SECRET not in caplog.text


def test_missing_login():
    with pytest.raises(LotwError):
        fetch_report("", "", opener=FakeOpener())


def test_sync_updates_logbook_and_bookmarks(caplog):
    caplog.set_level(logging.DEBUG)
    lb = Logbook()
    notes = []
    op = FakeOpener(CREDITS, QSLS, QSOS)  # QSLs first now, then the slow QSO report
    counts = sync_logbook(lb, "n4lr", SECRET, owncall="N4LR", progress=notes.append, opener=op, include_qsos=True)
    assert counts == {"credits": 1, "qsos": 1, "qsls": 1}
    assert 230 in lb.worked_dxcc and 339 in lb.confirmed_dxcc
    assert (240, "17m") in lb.confirmed_band and lb.dxcc_entity == 291
    assert "qso_qslsince=1900-01-01" in op.urls[1] and "qso_qsorxsince=1900-01-01" in op.urls[2]
    assert lb.lotw_last_qsl == "2026-08-15 21:30:28"
    assert lb.lotw_last_qso_rx == "2026-08-16 10:00:00"
    assert "LoTW up to date" in notes[-1]
    assert SECRET not in caplog.text and not any(SECRET in n for n in notes)

    # second sync is incremental
    op2 = FakeOpener(CREDITS, QSLS, QSOS)
    sync_logbook(lb, "n4lr", SECRET, opener=op2, include_qsos=True)
    assert "qso_qslsince=2026-08-15" in op2.urls[1]
    assert "qso_qsorxsince=2026-08-16" in op2.urls[2]


def test_all_qsos_only_when_asked(caplog):
    """By default: credits and confirmations only (two steps), numbered."""
    caplog.set_level(logging.INFO)
    lb = Logbook()
    notes, stages = [], []
    op = FakeOpener(CREDITS, QSLS, QSOS)
    counts = sync_logbook(lb, "n4lr", SECRET, owncall="N4LR", progress=notes.append, opener=op,
                          on_stage=stages.append)
    assert counts == {"credits": 1, "qsos": 0, "qsls": 1}
    assert len(op.urls) == 2 and stages == ["credits", "qsls"]
    assert any(n.startswith("Step 1 of 2 (DXCC credits)") for n in notes)
    assert any(n.startswith("Step 2 of 2 (confirmations)") for n in notes)
    assert "added 1 confirmations" in caplog.text and "qsls step done and saved" in caplog.text


def test_stages_and_carrying_on_after_a_stop():
    """Confirmations are saved before the long QSO download; if that one fails
    (app closed, LoTW gone), the next sync only fetches QSLs since then and
    does the QSO download in full."""
    lb = Logbook()
    stages = []

    class Stop(Exception):
        pass

    def on_stage(name):
        stages.append((name, 339 in lb.confirmed_dxcc))
        if name == "qsls":
            raise Stop  # like closing the app mid-way

    try:
        sync_logbook(lb, "n4lr", SECRET, owncall="N4LR", opener=FakeOpener(CREDITS, QSLS, QSOS), on_stage=on_stage,
                     include_qsos=True)
    except Stop:
        pass
    assert [n for n, _ in stages] == ["credits", "qsls"]
    assert stages[-1][1]  # the QSLs are in before the QSO download starts
    assert lb.lotw_last_qsl and lb.lotw_last_qso_rx is None and lb.last_sync
    op = FakeOpener(CREDITS, QSLS, QSOS)
    sync_logbook(lb, "n4lr", SECRET, opener=op, include_qsos=True)
    assert "qso_qslsince=2026-08-15" in op.urls[1]  # carries on
    assert "qso_qsorxsince=1900-01-01" in op.urls[2]  # QSOs never finished: full


def test_credentials_without_keyring(monkeypatch):
    def broken():
        raise RuntimeError("no keyring")

    monkeypatch.setattr(credentials, "_keyring", broken)
    assert credentials.save("n4lr", SECRET) is False
    assert credentials.load() == (None, None)
    assert credentials.exists() is False
    credentials.delete()  # must not raise


def test_credentials_with_fake_keyring(monkeypatch):
    store = {}

    class KR:
        set_password = staticmethod(lambda s, k, v: store.__setitem__((s, k), v))
        get_password = staticmethod(lambda s, k: store.get((s, k)))
        delete_password = staticmethod(lambda s, k: store.pop((s, k)))

    monkeypatch.setattr(credentials, "_keyring", lambda: KR)
    assert credentials.save("n4lr", SECRET)
    assert credentials.load() == ("n4lr", SECRET)
    credentials.delete()
    assert credentials.exists() is False


# The real reply LoTW sends when a login has two DXCC award accounts.
TWO_ACCOUNTS = (
    "The Logbook account of N4LR contains multiple (2) Logbook DXCC Award Accounts.\r\r\n"
    " You must specify either:\r\r\n"
    "   (a) the Entity, by means of the 'entity' parameter; or\r\r\n"
    "   (b) the Logbook DXCC account ID, by means of the 'ac_acct' parameter\r\r\n"
    "for the Logbook DXCC Award Account that you want reported.\r\r\n\r\r\n"
    "Account ID    Entity\r\r\n"
    "    1           291 (N4LR - UNITED STATES OF AMERICA)\r\r\n"
    "    2           291 (N4ABZ - UNITED STATES OF AMERICA)\r\r\n\r\r\n"
    "Failed to retrieve a Logbook DXCC Award Account for N4LR.\r\r\n\r\r\n"
    "ARRL Logbook of the World  QSL Card Report\r\r\n"
    "<ADIFVER:5>3.0.5\r\r\n<PROGRAMID:17>LoTW qslcards.php\r\r\n<PROGRAMVERSION:6>v1.5.3\r\r\n\r\r\n<eoh>\r\r\n"
)


def test_parse_accounts():
    accts = parse_dxcc_accounts(TWO_ACCOUNTS)
    assert [(a.id, a.entity, a.callsign) for a in accts] == [(1, 291, "N4LR"), (2, 291, "N4ABZ")]


def test_two_accounts_is_an_error_not_zero_credits():
    with pytest.raises(DxccAccountChoice) as ei:
        fetch_dxcc_credits("n4lr", SECRET, opener=FakeOpener(TWO_ACCOUNTS))
    assert len(ei.value.accounts) == 2 and "1 = N4LR" in str(ei.value)


EMPTY_CREDITS = "<PROGRAMID:17>LoTW qslcards.php<eoh>\r\n"


def test_empty_credits_report_is_not_an_error():
    assert "<eoh>" in fetch_dxcc_credits("n4lr", SECRET, opener=FakeOpener(EMPTY_CREDITS))


def test_sync_without_dxcc_account_still_gets_qsls_and_qsos():
    lb = Logbook()
    notes = []
    counts = sync_logbook(lb, "n4lr", SECRET, progress=notes.append, opener=FakeOpener(EMPTY_CREDITS, QSLS, QSOS),
                          include_qsos=True)
    assert counts["credits"] == 0 and counts["qsls"] > 0 and counts["qsos"] > 0
    assert lb.stats()["dxcc_confirmed"] > 0
    assert any("No DXCC award credits" in n for n in notes)


def test_sync_picks_account_matching_callsign_and_remembers_it():
    lb = Logbook()
    notes = []
    op = FakeOpener(TWO_ACCOUNTS, CREDITS, QSOS, QSLS)
    counts = sync_logbook(lb, "n4lr", SECRET, owncall="N4LR", progress=notes.append, opener=op)
    assert counts["credits"] == 1
    assert "ac_acct=1" in op.urls[1]
    assert lb.dxcc_account_id == 1
    assert any("account 1 (N4LR)" in n for n in notes)
    op2 = FakeOpener(CREDITS, QSOS, QSLS)  # next time: straight to account 1
    sync_logbook(lb, "n4lr", SECRET, owncall="N4LR", opener=op2)
    assert "ac_acct=1" in op2.urls[0]


def test_sync_other_callsign_account():
    lb = Logbook()
    op = FakeOpener(TWO_ACCOUNTS, CREDITS, QSOS, QSLS)
    sync_logbook(lb, "n4lr", SECRET, owncall="N4ABZ", opener=op)
    assert "ac_acct=2" in op.urls[1]


def test_sync_no_matching_account_asks():
    with pytest.raises(DxccAccountChoice):
        sync_logbook(Logbook(), "n4lr", SECRET, owncall="W1AW", opener=FakeOpener(TWO_ACCOUNTS))


def busy(code=503):
    return urllib.error.HTTPError("https://x/?password=" + SECRET, code, "busy", {}, None)


def test_busy_lotw_is_retried(monkeypatch):
    import services.lotw as L

    waits = []
    monkeypatch.setattr(L.time, "sleep", waits.append)
    notes = []
    op = FakeOpener(busy(503), busy(504), QSLS)
    text = fetch_report("n4lr", SECRET, progress=notes.append, opener=op)
    assert "<eoh>" in text and sum(waits) == 90 and len(op.urls) == 3  # a second at a time
    assert any("busy" in n and "Try 2 of 4 in 30 seconds" in n for n in notes)
    assert any("Try 3 of 4 in 1 seconds" in n for n in notes)
    assert not any(SECRET in n for n in notes)


def test_busy_lotw_gives_up_cleanly(monkeypatch):
    import services.lotw as L

    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    with pytest.raises(LotwError, match="still busy") as ei:
        fetch_report("n4lr", SECRET, opener=FakeOpener(busy(), busy(), busy(), busy()))
    assert SECRET not in str(ei.value)


def test_sync_hands_over_each_download():
    got = []
    sync_logbook(Logbook(), "n4lr", SECRET, opener=FakeOpener(CREDITS, QSLS, QSOS), include_qsos=True,
                 on_download=lambda kind, text: got.append((kind, text)))
    assert [k for k, _ in got] == ["credits", "confirmations", "qsos"]
    assert got[1][1] == QSLS


def test_sync_carries_on_if_keeping_a_download_fails():
    def boom(kind, text):
        raise OSError("disk full")
    counts = sync_logbook(Logbook(), "n4lr", SECRET, opener=FakeOpener(CREDITS, QSLS), on_download=boom)
    assert counts["qsls"] == 1


def test_cancel_stops_the_busy_wait(monkeypatch):
    import services.lotw as L

    slept = []
    monkeypatch.setattr(L.time, "sleep", slept.append)

    def progress(msg):
        if len(slept) >= 3:  # Cancel pressed 3 seconds into the wait
            raise L.LotwCancelled("cancelled")

    with pytest.raises(L.LotwCancelled):
        fetch_report("n4lr", SECRET, progress=progress, opener=FakeOpener(busy(), QSLS))
    assert len(slept) == 3
