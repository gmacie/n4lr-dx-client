"""The cluster session written to a file, for sending to a sysop.

Two files, each line with a UTC time:
  cluster.log  what you'd send a sysop: every command sent ("> " in front),
               the node's replies and messages, connect / disconnect notes ("== ")
  spots.log    the spot lines ("DX de ...", and CC Cluster's CC11^ lines)
The password is never written. Each rolls over at 5 MB, keeping the three
before it (cluster.log.1 .. .3, spots.log.1 .. .3).
"""

from __future__ import annotations

import logging
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
BACKUPS = 3


SPOTS_FILE = "spots.log"


def is_spot(line: str) -> bool:
    """A spot the node sent (it goes to spots.log, not cluster.log)."""
    t = line.lstrip()
    return t.startswith("DX de ") or t.startswith("CC11^") or t.startswith("CC1^")


def _file_log(name: str, path: Path) -> logging.Logger | None:
    log = logging.getLogger(name)
    log.setLevel(logging.INFO)
    log.propagate = False  # not in app.log
    try:
        h = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    except OSError:
        return None
    fmt = logging.Formatter("%(asctime)sZ %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    fmt.converter = time.gmtime
    h.setFormatter(fmt)
    log.addHandler(h)
    return log


class ClusterLogFile:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.spots_path = self.path.with_name(SPOTS_FILE)
        self._log = _file_log(f"cluster.session.{id(self)}", self.path)
        self._spots = _file_log(f"cluster.spots.{id(self)}", self.spots_path)
        self.ok = self._log is not None
        if self._log is None:
            self._log = logging.getLogger(f"cluster.session.{id(self)}")
            self._log.propagate = False

    def received(self, line: str) -> None:
        if is_spot(line):
            if self._spots is not None:
                self._spots.info("%s", line)
            return
        self._log.info("%s", line)

    def sent(self, text: str) -> None:
        self._log.info("> %s", text)

    def note(self, text: str) -> None:
        self._log.info("== %s", text)

    def close(self) -> None:
        for log in (self._log, self._spots):
            for h in list(log.handlers) if log is not None else []:
                h.close()
                log.removeHandler(h)


def show_in_folder(path: Path) -> None:
    """Open the file manager at the file (selected, on Windows)."""
    path = Path(path)
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(path)] if path.exists() else ["explorer", str(path.parent)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])
