"""Text colour for each band on Live Spots, like the old VE7CC client.

A short fixed list of colours to pick from (no colour wheel). Each has a
shade for the dark theme and a darker one for the light theme, so the same
choice reads well in both. "Normal" is the theme's ordinary text colour.
Two bands may share a colour.
"""

from __future__ import annotations

NORMAL = "Normal"

# name -> (dark theme, light theme)
PALETTE: dict[str, tuple[str, str]] = {
    "Red": ("#EF5350", "#C62828"),
    "Orange": ("#FFA726", "#D84315"),
    "Amber": ("#FFCA28", "#A15C00"),
    "Yellow": ("#FFEE58", "#8A7400"),
    "Lime": ("#C0CA33", "#5F7A00"),
    "Green": ("#66BB6A", "#2E7D32"),
    "Teal": ("#26A69A", "#00695C"),
    "Cyan": ("#26C6DA", "#00838F"),
    "Light blue": ("#4FC3F7", "#0277BD"),
    "Blue": ("#7986CB", "#1A3EC2"),
    "Purple": ("#BA68C8", "#6A1B9A"),
    "Magenta": ("#F06292", "#B0006F"),
    "Pink": ("#F8BBD0", "#C2185B"),
    "Brown": ("#BCAAA4", "#6D4C41"),
    "Grey": ("#9E9E9E", "#616161"),
    "White / Black": ("#FFFFFF", "#000000"),
}

NAMES = [NORMAL, *PALETTE]


def clean(choices: dict | None) -> dict[str, str]:
    """Keep only known colour names; Normal is the same as not set."""
    out = {}
    for band, name in (choices or {}).items():
        if isinstance(band, str) and name in PALETTE:
            out[band] = name
    return out


def hex_for(name: str | None, light: bool) -> str | None:
    """The colour to draw with, or None for the theme's normal text."""
    pair = PALETTE.get(name or "")
    if pair is None:
        return None
    return pair[1] if light else pair[0]


def text_colors(choices: dict, light: bool) -> dict[str, str]:
    """band -> colour to draw with, for the bands that have one."""
    out = {}
    for band, name in clean(choices).items():
        h = hex_for(name, light)
        if h:
            out[band] = h
    return out
