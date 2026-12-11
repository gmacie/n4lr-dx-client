"""Sending a spot to the cluster: DX <freq kHz> <call> <comment>."""

from __future__ import annotations

import re

_CALL = re.compile(r"^[A-Z0-9]+(?:/[A-Z0-9]+)*$")


def spot_command(freq: str | None, call: str | None, comment: str | None) -> tuple[str, str]:
    """("DX 14025.0 K1ABC TNX QSO", "") or ("", why it can't be sent)."""
    f = (freq or "").strip().replace(",", ".")
    c = (call or "").strip().upper()
    try:
        khz = float(f)
    except ValueError:
        return "", "Freq in kHz, e.g. 14025"
    if not 1800 <= khz <= 450000:
        return "", "Freq in kHz, e.g. 14025"
    if not c or not _CALL.match(c) or not any(ch.isdigit() for ch in c):
        return "", "DX call isn't a callsign"
    text = " ".join((comment or "").split())[:30]
    return f"DX {khz:.1f} {c}" + (f" {text}" if text else ""), ""
