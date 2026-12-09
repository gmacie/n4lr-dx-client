from datetime import date, datetime, timezone

import pytest

from services.wwv import WwvLog, WwvReport, parse_line

NOW = datetime(2026, 12, 2, 22, 10, tzinfo=timezone.utc)


@pytest.mark.parametrize("line,expect", [
    ("02-Dec-2026   21   114   5   1 Minor w/R1 -> No Storms        <VE7CC>",
     WwvReport(date(2026, 12, 2), 21, 114, 5, 1, "Minor w/R1 -> No Storms", "VE7CC")),
    ("30-Nov-2026    0   102  11   2 No Storms -> No Storms        <AE5E>",
     WwvReport(date(2026, 11, 30), 0, 102, 11, 2, "No Storms -> No Storms", "AE5E")),
    ("29-Nov-2026   21   102  12   1 Minor w/G1 -> No Storms        <VE7CC>",
     WwvReport(date(2026, 11, 29), 21, 102, 12, 1, "Minor w/G1 -> No Storms", "VE7CC")),
    ("23-Dec-2025   15   133  25   4 Minor",  # old app's sample, no source
     WwvReport(date(2025, 12, 23), 15, 133, 25, 4, "Minor", "")),
    ("WWV de W0MU <21>:   SFI=114, A=5, K=1, Minor w/R1 -> No Storms",
     WwvReport(date(2026, 12, 2), 21, 114, 5, 1, "Minor w/R1 -> No Storms", "W0MU")),
])
def test_parse(line, expect):
    assert parse_line(line, NOW) == expect


def test_live_hour_ahead_is_yesterday():
    r = parse_line("WWV de VE7CC <23>: SFI=114, A=5, K=1, No Storms", NOW)  # 23Z hasn't happened yet today
    assert r.day == date(2026, 12, 1)


@pytest.mark.parametrize("line", [
    "DX de K1TTT-2:   7005.5  VP8PJ    up 2   2210Z",
    "N4LR-22 de N4ZKF-1 02-Dec-2026 2210Z >",
    "WWV",
    "Date        Hour   SFI   A   K Forecast",
    "02-Dec-2026   99   114   5   1 nonsense <X>",
    "",
])
def test_not_wwv(line):
    assert parse_line(line, NOW) is None


def test_log_dedupes_and_orders():
    log = WwvLog()
    a = parse_line("02-Dec-2026   21   114   5   1 Minor w/R1 -> No Storms        <VE7CC>", NOW)
    b = parse_line("02-Dec-2026   18   108   3   1 Minor w/R1 -> No Storms        <VE7CC>", NOW)
    live = parse_line("WWV de W0MU <21>: SFI=114, A=5, K=1, Minor w/R1 -> No Storms", NOW)
    assert log.add(a) and log.add(b)
    assert not log.add(a)  # SH/WWV again
    assert not log.add(live)  # same report from another node
    assert [r.hour for r in log.reports()] == [18, 21]
    log.clear()
    assert len(log) == 0 and log.dirty


def test_real_n4zkf_reply():
    """The actual SH/WWV/25 reply from dxc.n4zkf.com, 2 Dec 2026 (note the
    space-padded single-digit days)."""
    from pathlib import Path

    text = (Path(__file__).with_name("data") / "sh_wwv_25_n4zkf.txt").read_text()
    log = WwvLog()
    for line in text.splitlines():
        r = parse_line(line, NOW)
        if r:
            log.add(r)
    reps = log.reports()
    assert len(reps) == 25
    assert (reps[0].day, reps[0].hour, reps[0].a, reps[0].source) == (date(2026, 11, 29), 21, 12, "VE7CC")
    assert reps[9].day == date(2026, 12, 1) and reps[9].hour == 0  # " 1-Dec-2026    0"
    assert (reps[-1].sfi, reps[-1].forecast) == (114, "Minor w/R1 -> No Storms")


from services.wwv import WcyReport, parse_wcy_line  # noqa: E402


def test_wcy_reply_row():
    r = parse_wcy_line(" 9-Dec-2026   10    121    6    2     1   42 eru     act        no <DK0WCY-2>", NOW)
    assert r == WcyReport(date(2026, 12, 9), 10, 121, 6, 2, 1, 42, "eru", "act", False, "DK0WCY-2")
    # a WCY row is not mistaken for a WWV one when checked first, and WWV rows aren't WCY
    assert parse_wcy_line("02-Dec-2026   21   114   5   1 Minor w/R1 -> No Storms        <VE7CC>") is None


def test_wcy_live_broadcast():
    r = parse_wcy_line("WCY de DK0WCY-2 <21> : K=2 expK=1 A=6 R=42 SFI=121 SA=eru GMF=act Au=yes", NOW)
    assert (r.day, r.hour, r.sfi, r.k, r.expk, r.r, r.sa, r.gmf, r.aurora, r.source) == \
        (date(2026, 12, 2), 21, 121, 2, 1, 42, "eru", "act", True, "DK0WCY-2")


def test_wcy_words():
    from services.wwv import wcy_word
    assert wcy_word("eru") == "eruptive" and wcy_word("ACT") == "active" and wcy_word("xyz") == "xyz"
