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
