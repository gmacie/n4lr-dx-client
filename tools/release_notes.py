"""Print the GitHub release notes for a version: its What's new section
(src/assets/whats_new.md), then the install note. Used by release.yml.

    python tools/release_notes.py v0.9.24-beta.1 notes.md
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app import whats_new  # noqa: E402

INSTALL = """**To install:** download the `-windows.zip` below, right-click it and choose
**Extract All**, then run `lrspots.exe` from the folder you extracted to.
Don't run it from inside the zip: it needs the files beside it (otherwise you get
a "battery_plus plugin is missing" error). More in the
[FAQ](https://github.com/gmacie/n4lr-dx-client/blob/main/docs/FAQ.md#how-do-i-install-it); upgrading
without losing your settings is
[here](https://github.com/gmacie/n4lr-dx-client/blob/main/docs/FAQ.md#how-do-i-install-a-new-version-without-losing-my-settings).


**Linux (test version):** download the `-linux-x64.tar.gz`, unpack it
(`tar -xzf ...`) and run `LRspots/lrspots`. Install `espeak-ng` for voice
alerts. More in the
[FAQ](https://github.com/gmacie/n4lr-dx-client/blob/main/docs/FAQ.md#is-there-a-linux-version).

Website: https://www.lrspots.com"""


def notes(version: str) -> str:
    md = whats_new.section(whats_new.load(), version)
    num = ".".join(map(str, whats_new.version_key(version)))
    head = f"## What's new in {num}\n\n{md}\n\n" if md else ""
    return head + INSTALL + "\n"


if __name__ == "__main__":
    text = notes(sys.argv[1] if len(sys.argv) > 1 else "")
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
