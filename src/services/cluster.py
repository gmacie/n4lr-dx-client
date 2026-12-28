"""DX cluster telnet client.

Understands both line formats:
  * CC11 (CC-Cluster after `set/ve7cc`): ^-separated, includes the DX grid
  * standard "DX de SPOTTER:  freq  CALL  comment  1234Z" (any cluster)

The parser functions are pure and tested; ClusterClient does the network
part: login, init commands, reconnect with backoff, and a command queue
for things typed in the UI (sh/dx, etc).
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

from engine.spot import Spot

log = logging.getLogger(__name__)

# ---------------------------------------------------------------- parsing

# CC11 fields (VE7CC CC-Cluster format)
_CC_FREQ, _CC_CALL, _CC_DATE, _CC_TIME, _CC_COMMENT, _CC_SPOTTER = 1, 2, 3, 4, 5, 6
_CC_NODE, _CC_DX_STATE, _CC_SPOTTER_STATE = 9, 14, 15
_CC_DX_GRID, _CC_SPOTTER_GRID = 18, 19

_DX_DE = re.compile(
    r"^DX de\s+(?P<spotter>[A-Z0-9/#-]+):?\s+(?P<freq>\d+(?:\.\d+)?)\s+(?P<call>[A-Z0-9/]+)\s+"
    r"(?P<comment>.*?)\s*(?P<time>\d{4})Z(?:\s+(?P<loc>[A-R]{2}\d{2}))?\s*$",
    re.IGNORECASE,
)
_GRID = re.compile(r"^[A-R]{2}\d{2}([A-X]{2})?$", re.IGNORECASE)


def _spot_time(hhmm: str, now: datetime, day: datetime | None = None) -> datetime:
    """Turn "2213" into a full UTC time. Without a date, assume the most
    recent such time (a 2359Z spot arriving at 0001Z is from yesterday)."""
    try:
        h, m = int(hhmm[:2]), int(hhmm[2:4])
        base = (day or now).replace(hour=h, minute=m, second=0, microsecond=0)
    except (ValueError, IndexError):
        return now
    if day is None and base > now + timedelta(minutes=5):
        base -= timedelta(days=1)
    return base


def parse_cc11(line: str, now: datetime | None = None) -> Spot | None:
    parts = line.split("^")
    if len(parts) < 8 or parts[0] != "CC11":
        return None
    now = now or datetime.now(timezone.utc)
    try:
        freq = float(parts[_CC_FREQ])
    except ValueError:
        return None
    call = parts[_CC_CALL].strip()
    if not call:
        return None

    day = None
    try:  # "30-Nov-2026"
        day = datetime.strptime(parts[_CC_DATE].strip(), "%d-%b-%Y").replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    when = _spot_time(parts[_CC_TIME].strip().rstrip("Z"), now, day)

    def field(i: int) -> str | None:
        v = parts[i].strip() if len(parts) > i else ""
        return v or None

    grid = field(_CC_DX_GRID) or ""
    sgrid = field(_CC_SPOTTER_GRID) or ""
    return Spot(
        dx_call=call,
        freq_khz=freq,
        spotter=parts[_CC_SPOTTER],
        time=when,
        comment=parts[_CC_COMMENT].strip(),
        dx_grid=grid if _GRID.match(grid) else None,
        node=field(_CC_NODE),
        dx_state=field(_CC_DX_STATE),
        spotter_state=field(_CC_SPOTTER_STATE),
        spotter_grid=sgrid.upper() if _GRID.match(sgrid) else None,
    )


def parse_dx_de(line: str, now: datetime | None = None) -> Spot | None:
    m = _DX_DE.match(line.strip())
    if not m:
        return None
    now = now or datetime.now(timezone.utc)
    try:
        freq = float(m["freq"])
    except ValueError:
        return None
    return Spot(
        dx_call=m["call"],
        freq_khz=freq,
        spotter=m["spotter"].rstrip(":"),
        time=_spot_time(m["time"], now),
        comment=m["comment"].strip(),
    )


def parse_line(line: str, now: datetime | None = None) -> Spot | None:
    line = line.strip()
    if line.startswith("CC11^"):
        return parse_cc11(line, now)
    if line[:5].upper() == "DX DE":
        return parse_dx_de(line, now)
    return None


# ---------------------------------------------------------------- client


@dataclass
class ClusterConfig:
    host: str = "dxc.n4zkf.com"
    port: int = 7373
    callsign: str = ""  # e.g. "N4LR-22"
    password: str = ""  # sysops: sent only when the node asks for it after the call
    init_commands: list[str] = field(default_factory=lambda: ["set/ve7cc"])  # CC Cluster commands
    idle_timeout_s: float = 600  # reconnect if nothing arrives for this long
    software: str = ""  # what we know the node runs ("cc", "dxspider", "arcluster"; "" = don't know)
    # after logging in to DXSpider or AR-Cluster: {software: [commands]} (Settings.cluster_startup)
    other_init: dict = field(default_factory=dict)
    station: object = None  # app.dialects.Station: your name, QTH, grid, lat/lon, sent after those


def is_cc(software: str) -> bool:
    """Send CC Cluster's own commands (set/ve7cc, SH/FILTER DXBM...)? On CC
    Cluster, and when we don't know (one error line is harmless); never on
    DXSpider, AR-Cluster or GoCluster. (app.dialects decides.)"""
    from app.dialects import dialect_for  # noqa: PLC0415

    return dialect_for(software).key == "cc"


def startup_commands(cfg: ClusterConfig, software: str) -> list[str]:
    """What to send once logged in: CC Cluster's set/ve7cc on CC (or not known),
    else the user's commands for that software (AR-Cluster's announce/beacon off)."""
    from app.dialects import dialect_for  # noqa: PLC0415

    d = dialect_for(software)
    cmds = d.startup(cfg.init_commands, cfg.other_init, cfg.callsign)
    return cmds + (d.station(cfg.station) if cfg.station is not None else [])


SpotHandler = Callable[[Spot], Awaitable[None] | None]
TextHandler = Callable[[str], Awaitable[None] | None]


async def _call(fn, arg):
    if fn is None:
        return
    r = fn(arg)
    if asyncio.iscoroutine(r):
        await r


class ClusterClient:
    BACKOFF = (5, 10, 20, 40, 60)

    def __init__(
        self,
        config: ClusterConfig,
        on_spot: SpotHandler,
        on_text: TextHandler | None = None,
        on_status: TextHandler | None = None,
        open_connection=asyncio.open_connection,
        on_raw: Callable[[str, str], None] | None = None,
    ):
        """on_raw(direction, line): every line received ("<") and sent (">"),
        for the session log file. The password is passed as "(password)"."""
        if not config.callsign:
            raise ValueError("a callsign is needed to log in to the cluster")
        self.cfg = config
        self.on_spot = on_spot
        self.on_text = on_text
        self.on_status = on_status
        self._open = open_connection
        self.on_raw = on_raw
        self._commands: asyncio.Queue[str] = asyncio.Queue()
        self._stop = asyncio.Event()
        self.connected = False
        self.software = ""  # from the welcome text: "cc", "dxspider", "arcluster" or "" (services.clusters)

    def send(self, command: str) -> None:
        """Queue a command typed by the user (sent when connected)."""
        self._commands.put_nowait(command.strip())

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            try:
                await self._session()
                attempt = 0  # clean session: reset backoff
            except (OSError, asyncio.TimeoutError, ConnectionError) as e:
                await _call(self.on_status, f"Cluster connection lost ({type(e).__name__})")
                log.warning("cluster: %s", e)
            if self._stop.is_set():
                break
            delay = self.BACKOFF[min(attempt, len(self.BACKOFF) - 1)]
            attempt += 1
            await _call(self.on_status, f"Reconnecting in {delay}s...")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
        await _call(self.on_status, "Disconnected")

    async def _session(self) -> None:
        c = self.cfg
        await _call(self.on_status, f"Connecting to {c.host}:{c.port}...")
        reader, writer = await asyncio.wait_for(self._open(c.host, c.port), timeout=20)
        self.connected = True
        try:
            await self._login(reader, writer)
            from services.clusters import SOFTWARE  # noqa: PLC0415

            self.software = self.software or c.software  # the welcome text first, else what we were told
            kind = f" ({SOFTWARE[self.software]})" if self.software in SOFTWARE else ""
            await _call(self.on_status, f"Connected to {c.host} as {c.callsign.upper()}{kind}")
            # set/ve7cc is CC Cluster's ("Unknown command" elsewhere); other nodes get their own
            for cmd in startup_commands(c, self.software):
                await self._write(writer, cmd)

            sender = asyncio.create_task(self._send_loop(writer))
            stopper = asyncio.create_task(self._stop.wait())
            try:
                while not self._stop.is_set():
                    reader_task = asyncio.create_task(reader.readline())
                    done, _ = await asyncio.wait(
                        {reader_task, stopper}, timeout=c.idle_timeout_s, return_when=asyncio.FIRST_COMPLETED
                    )
                    if stopper in done:
                        reader_task.cancel()
                        break
                    if not done:
                        reader_task.cancel()
                        raise ConnectionError("no data from cluster, reconnecting")
                    raw = reader_task.result()
                    if not raw:
                        raise ConnectionError("cluster closed the connection")
                    await self._handle(raw.decode("utf-8", errors="replace"))
            finally:
                sender.cancel()
                stopper.cancel()
        finally:
            self.connected = False
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def _login(self, reader, writer) -> None:
        """Wait for the login prompt (or 10 s of silence), then send the call."""
        buf = ""
        try:
            while True:
                chunk = await asyncio.wait_for(reader.read(1024), timeout=10)
                if not chunk:
                    raise ConnectionError("cluster closed before login")
                buf += chunk.decode("utf-8", errors="replace")
                low = buf.lower()
                if "login" in low or "call" in low or "please enter" in low:
                    break
                if len(buf) > 8000:
                    break
        except asyncio.TimeoutError:
            pass  # no prompt seen: send the call anyway
        from services.clusters import detect_software  # noqa: PLC0415

        self.software = detect_software(buf)  # "running AR-Cluster 6.6.269" and so on
        await self._write(writer, self.cfg.callsign.upper())
        if self.cfg.password:
            buf += await self._send_password(reader, writer, already=buf)
        # The same chunk can carry the prompt *and* the first spots.
        for line in buf.splitlines():
            await self._handle(line)

    async def _send_password(self, reader, writer, already: str = "") -> str:
        """Sysop login: wait (up to 10 s) for the node's password prompt, then
        send the password. Without a prompt nothing is sent, so the password
        can't end up as a command or a talk message. Never logged."""
        buf = ""
        # a fast node's prompt can arrive in the same chunk as the login prompt
        low_already = already.lower()
        last_login = max(low_already.rfind("login"), low_already.rfind("call"), low_already.rfind("please enter"))
        prompted = "password" in low_already[last_login + 1:] if last_login >= 0 else False
        try:
            while not prompted and "password" not in buf.lower():
                chunk = await asyncio.wait_for(reader.read(1024), timeout=10)
                if not chunk:
                    break  # node hung up: the main loop sees it and reconnects
                buf += chunk.decode("utf-8", errors="replace")
                if len(buf) > 8000:
                    break
        except asyncio.TimeoutError:
            pass
        if prompted or "password" in buf.lower():
            await self._write(writer, self.cfg.password, secret=True)
            await _call(self.on_text, "> (password sent)")
        else:
            log.warning("cluster: a password is set but the node didn't ask for one")
            await _call(self.on_text, "(a password is set, but this node didn't ask for one: not sent)")
        return buf

    async def _send_loop(self, writer) -> None:
        while True:
            cmd = await self._commands.get()
            await self._write(writer, cmd)
            await _call(self.on_text, f"> {cmd}")

    async def _write(self, writer, text: str, secret: bool = False) -> None:
        writer.write((text + "\r\n").encode())
        await writer.drain()
        self._raw(">", "(password)" if secret else text)

    def _raw(self, direction: str, line: str) -> None:
        if self.on_raw is not None:
            try:
                self.on_raw(direction, line)
            except Exception:  # a log file problem must never break the session
                log.exception("cluster session log failed")

    async def _handle(self, line: str) -> None:
        line = line.rstrip("\r\n")
        if not line.strip():
            return
        self._raw("<", line)
        spot = parse_line(line)
        if spot is not None:
            await _call(self.on_spot, spot)
        else:
            await _call(self.on_text, line)
