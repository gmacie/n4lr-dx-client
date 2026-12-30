import asyncio
from datetime import datetime, timezone

import pytest

from services.cluster import ClusterClient, ClusterConfig, parse_cc11, parse_dx_de, parse_line

NOW = datetime(2026, 11, 30, 22, 20, tzinfo=timezone.utc)

CC11 = ("CC11^14025.0^JA1ABC^30-Nov-2026^2213Z^CW 18 dB 28 WPM CQ^W3LPL-#^339^291^N4ZKF-2^45^25^8^5^^MD^JA^K"
        "^PM95^FM19")


# ------------------------------------------------------------ parsing


def test_cc11():
    s = parse_cc11(CC11, NOW)
    assert (s.dx_call, s.freq_khz, s.spotter, s.source) == ("JA1ABC", 14025.0, "W3LPL", "rbn")
    assert s.comment == "CW 18 dB 28 WPM CQ"
    assert s.dx_grid == "PM95"
    assert (s.node, s.dx_state, s.spotter_state, s.spotter_grid) == ("N4ZKF-2", None, "MD", "FM19")
    assert s.time == datetime(2026, 11, 30, 22, 13, tzinfo=timezone.utc)


def test_cc11_bad_grid_dropped():
    s = parse_cc11(CC11.replace("^PM95^", "^??^"), NOW)
    assert s.dx_grid is None


def test_cc11_short_or_bad():
    assert parse_cc11("CC11^abc^JA1ABC^x^y^z^W1AW^1", NOW) is None
    assert parse_cc11("CC11^14025", NOW) is None
    assert parse_cc11("CC24^14025.0^JA1ABC^a^b^c^d^e", NOW) is None


@pytest.mark.parametrize(
    "line,call,freq,spotter,comment,src",
    [
        ("DX de W3LPL-#:    14025.0  JA1ABC       CW 18 dB 28 WPM CQ             2213Z",
         "JA1ABC", 14025.0, "W3LPL", "CW 18 dB 28 WPM CQ", "rbn"),
        ("DX de N4LR:     50313.0  K5ZD         FT8 -12 EM12<>EM50              2214Z EM50",
         "K5ZD", 50313.0, "N4LR", "FT8 -12 EM12<>EM50", "cluster"),
        ("DX de K1TTT-2:   7005.5  VP8PJ                                         2210Z",
         "VP8PJ", 7005.5, "K1TTT", "", "cluster"),
    ],
)
def test_dx_de(line, call, freq, spotter, comment, src):
    s = parse_dx_de(line, NOW)
    assert (s.dx_call, s.freq_khz, s.spotter, s.comment, s.source) == (call, freq, spotter, comment, src)


def test_time_just_before_midnight_is_yesterday():
    now = datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc)
    s = parse_dx_de("DX de W1AW:  14025.0  JA1ABC   cq  2359Z", now)
    assert s.time == datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc)


def test_parse_line_dispatch():
    assert parse_line(CC11, NOW).dx_call == "JA1ABC"
    assert parse_line("dx de W1AW:  14025.0  JA1ABC   cq  2359Z", NOW).dx_call == "JA1ABC"
    assert parse_line("WWV de W0MU <18>:   SFI=150, A=5, K=1", NOW) is None
    assert parse_line("N4LR-22 de N4ZKF-2 30-Nov-2026 2215Z >", NOW) is None


# ------------------------------------------------------------ client


class FakeServer:
    """Plays one telnet session per connection from a script."""

    def __init__(self, sessions):
        self.sessions = list(sessions)
        self.written: list[list[str]] = []
        self.connects = 0

    async def open(self, host, port):
        self.connects += 1
        if not self.sessions:
            raise OSError("refused")
        lines = self.sessions.pop(0)
        if isinstance(lines, Exception):
            raise lines
        reader = asyncio.StreamReader()
        for ln in lines:
            reader.feed_data((ln + "\r\n").encode())
        reader.feed_eof()
        sent: list[str] = []
        self.written.append(sent)
        return reader, FakeWriter(sent)


class FakeWriter:
    def __init__(self, sent):
        self.sent = sent

    def write(self, data):
        self.sent.extend(x for x in data.decode().split("\r\n") if x)

    async def drain(self):
        pass

    def close(self):
        pass

    async def wait_closed(self):
        pass


def run_client(server, *, stop_after_spots=None, commands=(), connects=1, password="", software=""):
    spots, texts, status = [], [], []
    cfg = ClusterConfig(callsign="n4lr-22", password=password, software=software)
    client = None

    def on_spot(s):
        spots.append(s)
        if stop_after_spots and len(spots) >= stop_after_spots:
            client.stop()

    def on_status(msg):
        status.append(msg)
        if server.connects >= connects and msg.startswith("Reconnecting"):
            client.stop()

    client = ClusterClient(cfg, on_spot, texts.append, on_status, open_connection=server.open)
    client.BACKOFF = (0, 0, 0)
    for c in commands:
        client.send(c)

    async def main():
        await asyncio.wait_for(client.run(), timeout=5)

    asyncio.run(main())
    return spots, texts, status


def test_login_init_and_spots():
    server = FakeServer([["Welcome to N4ZKF", "Please enter your call:", CC11,
                          "DX de K1TTT-2:   7005.5  VP8PJ    up 2   2210Z", "WWV de W0MU: SFI=150"]])
    spots, texts, status = run_client(server)
    sent = server.written[0]
    assert sent[0] == "N4LR-22"  # login with SSID, upper-cased
    assert sent[1] == "set/ve7cc"
    assert [s.dx_call for s in spots] == ["JA1ABC", "VP8PJ"]
    assert any("WWV" in t for t in texts)
    assert any("Connected to dxc.n4zkf.com as N4LR-22" in s for s in status)


def test_sysop_password_sent_when_asked():
    server = FakeServer([["Please enter your call:", "Password:", CC11]])
    spots, texts, _ = run_client(server, password="s3cret!")
    sent = server.written[0]
    assert sent[:3] == ["N4LR-22", "s3cret!", "set/ve7cc"]
    assert len(spots) == 1
    assert not any("s3cret" in t for t in texts)  # never shown in the cluster log


def test_password_not_sent_without_a_prompt():
    server = FakeServer([["login:", CC11]])
    spots, texts, _ = run_client(server, password="s3cret!")
    assert "s3cret!" not in server.written[0]
    assert any("didn't ask for one" in t for t in texts)
    assert len(spots) == 1


def test_no_password_set_changes_nothing():
    server = FakeServer([["login:", "Password:", CC11]])
    run_client(server)
    assert server.written[0][:2] == ["N4LR-22", "set/ve7cc"]


def test_queued_commands_are_sent():
    server = FakeServer([["login:", CC11]])
    run_client(server, commands=["sh/dx 5"])
    assert "sh/dx 5" in server.written[0]


def test_reconnects_after_drop():
    server = FakeServer([OSError("refused"), ["login:", CC11]])
    spots, _, status = run_client(server, stop_after_spots=1, connects=2)
    assert server.connects == 2 and len(spots) == 1
    assert any("Reconnecting" in s for s in status)


def test_callsign_required():
    with pytest.raises(ValueError):
        ClusterClient(ClusterConfig(callsign=""), lambda s: None)


def test_settings_round_trip(tmp_path):
    from services.settings import Settings

    p = tmp_path / "settings.json"
    from engine import Account

    s = Settings(callsign="N4LR-22")
    s.add_account(Account.simple("N4LR", "EM50"))
    s.add_account(Account.simple("N4LR", "EM73"))
    s.save(p)
    back = Settings.load(p)
    assert back == s and back.base_call == "N4LR"
    assert back.get_default_account().name == "N4LR-EM50"  # first one added
    back.add_account(Account.simple("N4LR", "EM73"), make_default=True)
    assert back.get_default_account().name == "N4LR-EM73" and len(back.get_accounts()) == 2
    assert (back.cluster_host, back.cluster_port) == ("dxc.n4zkf.com", 7373)
    assert Settings.load(tmp_path / "missing.json") == Settings()


def test_session_log_file_gets_everything_but_the_password(tmp_path):
    from services.cluster_log import ClusterLogFile

    f = ClusterLogFile(tmp_path / "cluster.log")
    server = FakeServer([["Please enter your call:", "Password:", CC11, "Hello N4LR"]])
    spots, texts, status = [], [], []
    cfg = ClusterConfig(callsign="n4lr-22", password="s3cret!")
    client = None

    def on_spot(s):
        spots.append(s)

    def on_status(msg):
        f.note(msg)
        if msg.startswith("Reconnecting"):
            client.stop()

    client = ClusterClient(cfg, on_spot, texts.append, on_status, open_connection=server.open,
                           on_raw=lambda d, line: f.sent(line) if d == ">" else f.received(line))
    client.BACKOFF = (0, 0, 0)
    asyncio.run(asyncio.wait_for(client.run(), timeout=5))
    f.close()
    text = (tmp_path / "cluster.log").read_text(encoding="utf-8")
    assert "Please enter your call:" in text and "> N4LR-22" in text
    assert "> (password)" in text and "s3cret" not in text
    assert CC11 not in text and "Hello N4LR" in text and "> set/ve7cc" in text
    assert CC11 in (tmp_path / "spots.log").read_text(encoding="utf-8")  # spots have their own file
    assert "== Connected to" in text
    first = text.splitlines()[0]
    assert first[4] == "-" and first[19] == "Z"  # "2026-12-06 14:20:00Z ..."


def test_welcome_text_names_the_software():
    server = FakeServer([["Welcome to WS7I-1, running AR-Cluster 6.6.269.", "Enter your callsign", "login:",
                          "DX de K1TTT-2:   7005.5  VP8PJ    up 2   2210Z"]])
    _, _, status = run_client(server)
    assert any(s.endswith("as N4LR-22 (AR-Cluster)") for s in status)
    server = FakeServer([["Please enter your call:", CC11]])  # nothing named: no type shown
    _, _, status = run_client(server)
    assert any(s.endswith("as N4LR-22") for s in status)



def test_cc_commands_only_go_to_cc_cluster():
    # the welcome text says AR-Cluster: no set/ve7cc ("Unknown command" there)
    server = FakeServer([["Welcome to WS7I-1, running AR-Cluster 6.6.269.", "login:", "DX de K1TTT-2:   7005.5  VP8PJ    up 2   2210Z"]])
    run_client(server)
    assert "set/ve7cc" not in server.written[0]
    # known from the server list, even if the welcome text says nothing
    server = FakeServer([["login:", "DX de K1TTT-2:   7005.5  VP8PJ    up 2   2210Z"]])
    run_client(server, software="dxspider")
    assert "set/ve7cc" not in server.written[0]
    # CC Cluster, or not known yet: sent as before
    for sw in ("cc", ""):
        server = FakeServer([["login:", CC11]])
        run_client(server, software=sw)
        assert "set/ve7cc" in server.written[0]


def test_startup_commands_follow_the_node_software():
    from services.cluster import ClusterConfig, startup_commands
    from services.settings import Settings

    s = Settings()
    assert s.cluster_startup["arcluster"] == ["set announce output off", "set beacon output off"]
    cfg = ClusterConfig(init_commands=["set/ve7cc"], other_init=s.cluster_startup)
    assert startup_commands(cfg, "cc") == ["set/ve7cc"]
    assert startup_commands(cfg, "") == ["set/ve7cc"]  # not known yet: as before
    assert startup_commands(cfg, "arcluster") == ["set announce output off", "set beacon output off"]
    assert startup_commands(cfg, "dxspider") == []  # nothing set for DXSpider: nothing sent
    cfg.other_init["dxspider"] = ["  set/noannounce ", ""]
    assert startup_commands(cfg, "dxspider") == ["set/noannounce"]


def test_call_goes_into_other_node_commands():
    from app.node_types import with_call
    from services.cluster import ClusterConfig, startup_commands

    assert with_call("Set Dx Filter Not Skimmer or Call={call}", "n4lr-22") == \
        "Set Dx Filter Not Skimmer or Call=N4LR-22"
    assert with_call("Call={call}", "") == "Call=<your call>"
    cfg = ClusterConfig(callsign="k1abc-3", other_init={"arcluster": ["Set Dx Filter Call={call}"]})
    assert startup_commands(cfg, "arcluster") == ["Set Dx Filter Call=K1ABC-3"]


def test_startup_defaults_reach_old_settings(tmp_path):
    import json
    from services.cluster import ClusterConfig, startup_commands
    from services.settings import Settings

    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"cluster_startup": {"arcluster": []}}))  # saved by 0.9.28 before GoCluster
    s = Settings.load(f)
    assert s.cluster_startup["arcluster"] == []  # emptied on purpose: stays empty
    assert startup_commands(ClusterConfig(other_init=s.cluster_startup), "gocluster") == ["SET/VE7CC"]
