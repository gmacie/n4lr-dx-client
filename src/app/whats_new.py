"""What's new: the release notes in assets/whats_new.md.

    ## 0.9.24
    - **Alerts on your phone.** ...

After an upgrade the app shows, once, the sections newer than the version
you last saw (settings.whats_new_seen). A fresh install shows nothing (the
welcome dialog comes first). tools/release_notes.py prints one version's
section for its GitHub release.
"""

from __future__ import annotations

import re
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "assets" / "whats_new.md"
SHOW_MAX = 4  # sections at most, if you skipped a lot of versions
_HEADING = re.compile(r"^##\s+v?(\d+(?:\.\d+)*)\s*$")


def version_key(v: str) -> tuple[int, ...]:
    """"0.9.24" -> (0, 9, 24); "v0.9.24-beta.1" -> (0, 9, 24); junk -> ()."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", (v or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def parse(text: str) -> list[tuple[str, str]]:
    """[(version, markdown)], in file order (newest first). Comments are dropped."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    out: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m:
            out.append((m.group(1), []))
        elif out:
            out[-1][1].append(line)
    return [(v, "\n".join(lines).strip()) for v, lines in out]


def load(path: Path = FILE) -> list[tuple[str, str]]:
    try:
        return parse(path.read_text(encoding="utf-8"))
    except OSError:
        return []


def section(entries: list[tuple[str, str]], version: str) -> str:
    """One version's notes ("" if it has none)."""
    want = version_key(version)
    return next((md for v, md in entries if version_key(v) == want), "")


def to_show(entries: list[tuple[str, str]], seen: str, current: str) -> list[tuple[str, str]]:
    """The sections to show after an upgrade, newest first: newer than `seen`,
    up to `current`. Nothing seen yet (upgrading from before this existed):
    just the current one."""
    cur = version_key(current)
    if not seen:
        return [e for e in entries if version_key(e[0]) == cur]
    old = version_key(seen)
    if old >= cur:
        return []
    return [e for e in entries if old < version_key(e[0]) <= cur][:SHOW_MAX]
