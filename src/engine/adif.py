"""ADIF (.adi) parser.

Reads each field by its declared length, the way the ADIF spec intends, so
a value that happens to contain "<" or spans lines still comes out whole.
Field names are upper-cased; values are stripped.
"""

from __future__ import annotations

import re

_TAG = re.compile(r"<([A-Za-z0-9_]+)(?::(\d+))?(?::[A-Za-z])?>")


def parse_adif(text: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Return (header_fields, records)."""
    header: dict[str, str] = {}
    records: list[dict[str, str]] = []

    # No <EOH> means there is no header; records start at the top.
    has_header = re.search(r"<eoh>", text, re.IGNORECASE) is not None
    in_header = has_header
    current: dict[str, str] = {}

    pos = 0
    while True:
        m = _TAG.search(text, pos)
        if m is None:
            break
        name = m.group(1).upper()
        length = m.group(2)
        pos = m.end()

        if length is None:
            if name == "EOH":
                header = current
                current = {}
                in_header = False
            elif name == "EOR":
                if current and not in_header:
                    records.append(current)
                current = {}
            continue

        n = int(length)
        value = text[pos : pos + n]
        pos += n
        current[name] = value.strip()

    if current and not in_header:
        records.append(current)  # last record missing <EOR>
    return header, records
