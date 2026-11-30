"""LoTW download, with the network faked out."""

import io
import logging
import urllib.error

import pytest

from engine import Logbook
from services import credentials
from services.lotw import LotwError, fetch_report, sync_logbook

SECRET = "hunter2-SECRET"

QSLS = (
    "ARRL Logbook of the World Status Report\n<APP_LoTW_LASTQSL:19>2026-08-15 21:30:28<eoh>\n"
    "<CALL:6>JA1ABC<BAND:3>20M<MODE:2>CW<DXCC:3>339<QSO_DATE:8>20260105<QSL_RCVD:1>Y<eor>\n"
)
QSOS = (
    "ARRL Logbook of the World Status Report\n<APP_LoTW_LASTQSORX:19>2026-08-16 10:00:00<eoh>\n"
    "<CALL:5>DL1XX<BAND:3>40M<MODE:3>FT8<DXCC:3>230<QSO_DATE:8>20260610<QSL_RCVD:1>N<eor>\n"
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
        (urllib.error.HTTPError("https://x/?password=" + SECRET, 503, "busy", {}, None), "HTTP 503"),
        (urllib.error.URLError("no route"), "Can't reach"),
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
    op = FakeOpener(QSOS, QSLS)
    counts = sync_logbook(lb, "n4lr", SECRET, owncall="N4LR", progress=notes.append, opener=op)
    assert counts == {"qsos": 1, "qsls": 1}
    assert 230 in lb.worked_dxcc and 339 in lb.confirmed_dxcc
    assert lb.lotw_last_qsl == "2026-08-15 21:30:28"
    assert lb.lotw_last_qso_rx == "2026-08-16 10:00:00"
    assert "LoTW up to date" in notes[-1]
    assert SECRET not in caplog.text and not any(SECRET in n for n in notes)

    # second sync is incremental
    op2 = FakeOpener(QSOS, QSLS)
    sync_logbook(lb, "n4lr", SECRET, opener=op2)
    assert "qso_qsorxsince=2026-08-16" in op2.urls[0]
    assert "qso_qslsince=2026-08-15" in op2.urls[1]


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
