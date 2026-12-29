"""Is there a newer release on GitHub?

Asks the GitHub API for the newest release, pre-releases (the -beta tags)
included: GitHub's own /releases/latest page skips pre-releases.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass

from version import USER_AGENT

REPO = "gmacie/n4lr-dx-client"
REPO_URL = f"https://github.com/{REPO}"
RELEASES_URL = f"{REPO_URL}/releases"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=10"


@dataclass
class Release:
    tag: str  # "v0.8.2-beta.1"
    url: str  # its page on GitHub
    published: str  # "2026-12-05"
    prerelease: bool


def version_tuple(v: str) -> tuple:
    """'v0.8.2-beta.1' / '0.8.2' -> (0, 8, 2, beta?, n). A final release sorts
    after its betas."""
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)(?:-[a-z]+\.?(\d+))?", (v or "").strip().lower())
    if not m:
        return (0, 0, 0, 0, 0)
    major, minor, patch, pre = m.groups()
    return (int(major), int(minor), int(patch), 0 if pre is not None else 1, int(pre or 0))


def newest(releases: list[dict]) -> Release | None:
    best = None
    for r in releases:
        if r.get("draft"):
            continue
        rel = Release(tag=r.get("tag_name", ""), url=r.get("html_url") or RELEASES_URL,
                      published=(r.get("published_at") or "")[:10], prerelease=bool(r.get("prerelease")))
        if best is None or version_tuple(rel.tag) > version_tuple(best.tag):
            best = rel
    return best


def fetch_newest(timeout: float = 10.0) -> Release | None:
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return newest(json.load(resp))


def is_newer(release: Release | None, current: str) -> bool:
    """True when the release is a later version than `current`, comparing
    numbers only: 0.8.2-beta.1 is the same version as 0.8.2."""
    return release is not None and version_tuple(release.tag)[:3] > version_tuple(current)[:3]
