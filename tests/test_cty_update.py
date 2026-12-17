import io
import urllib.error
from pathlib import Path

import pytest

from services.cty_update import CtyUpdateError, check, download, installed_version, nice_version, version_of

SAMPLE = (Path(__file__).with_name("data") / "cty_sample.dat").read_text(encoding="latin-1")


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def opener_for(text):
    return lambda req, timeout: Resp(text.encode("latin-1"))


def test_version():
    assert version_of(SAMPLE) is not None
    assert nice_version("20251201") == "2025-12-01"
    assert nice_version(None) == "unknown version"


def test_download_installs(tmp_path):
    dest = tmp_path / "cty.dat"
    msg = download(dest, opener=opener_for(SAMPLE))
    assert dest.exists() and "updated" in msg
    assert installed_version(dest) == version_of(SAMPLE)
    assert "already current" in download(dest, opener=opener_for(SAMPLE))


def test_bad_downloads_keep_old_file(tmp_path):
    dest = tmp_path / "cty.dat"
    dest.write_text(SAMPLE, encoding="latin-1")
    half = SAMPLE[: len(SAMPLE) // 3]
    for bad in ("<html><body>Not found</body></html>", half):
        with pytest.raises(CtyUpdateError):
            download(dest, opener=opener_for(bad))
    assert dest.read_text(encoding="latin-1") == SAMPLE

    def http404(req, timeout):
        raise urllib.error.HTTPError("u", 404, "nf", {}, None)

    with pytest.raises(CtyUpdateError, match="404"):
        download(dest, opener=http404)

    def down(req, timeout):
        raise OSError("no network")

    with pytest.raises(CtyUpdateError, match="reach"):
        download(dest, opener=down)


def test_check_accepts_sample():
    assert len(check(SAMPLE).entities) == 346


CHALLENGE = "<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>check</body></html>"


def test_web_page_download_says_vpn_and_keeps_old_file(tmp_path):
    dest = tmp_path / "cty.dat"
    dest.write_text(SAMPLE, encoding="latin-1")
    with pytest.raises(CtyUpdateError, match="VPN"):
        download(dest, opener=opener_for(CHALLENGE))
    assert dest.read_text(encoding="latin-1") == SAMPLE


def test_load_file(tmp_path):
    from services.cty_update import load_file
    src, dest = tmp_path / "Downloads-cty.dat", tmp_path / "cty.dat"
    src.write_text(SAMPLE, encoding="latin-1")
    assert "updated" in load_file(src, dest) and installed_version(dest) == version_of(SAMPLE)
    # a saved web page is refused, and says what to save instead
    page = tmp_path / "page.dat"
    page.write_text(CHALLENGE, encoding="latin-1")
    with pytest.raises(CtyUpdateError, match="save the file itself"):
        load_file(page, dest)
    with pytest.raises(CtyUpdateError, match="can't read"):
        load_file(tmp_path / "missing.dat", dest)
    assert installed_version(dest) == version_of(SAMPLE)
