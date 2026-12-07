"""The cluster session written to a file, for sending to a sysop.

data\\cluster.log gets every line the node sends (spots included), every
command sent to it ("> " in front) and connect / disconnect notes ("== "),
each with a UTC time. The password is never written. The file rolls over
at 5 MB, keeping the three before it (cluster.log.1 .. .3).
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


class ClusterLogFile:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._log = logging.getLogger(f"cluster.session.{id(self)}")
        self._log.setLevel(logging.INFO)
        self._log.propagate = False  # not in app.log
        try:
            h = RotatingFileHandler(self.path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
            fmt = logging.Formatter("%(asctime)sZ %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
            fmt.converter = time.gmtime
            h.setFormatter(fmt)
            self._log.addHandler(h)
            self.ok = True
        except OSError:
            self.ok = False

    def received(self, line: str) -> None:
        self._log.info("%s", line)

    def sent(self, text: str) -> None:
        self._log.info("> %s", text)

    def note(self, text: str) -> None:
        self._log.info("== %s", text)

    def close(self) -> None:
        for h in list(self._log.handlers):
            h.close()
            self._log.removeHandler(h)


def show_in_folder(path: Path) -> None:
    """Open the file manager at the file (selected, on Windows)."""
    path = Path(path)
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(path)] if path.exists() else ["explorer", str(path.parent)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])
