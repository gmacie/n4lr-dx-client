import sys
from pathlib import Path

from app import whats_new as W

TEXT = """# What's new
<!-- a comment
## 9.9.9 not this -->
## 0.9.24
- phone alerts

## 0.9.23
- renamed

## 0.9.22
- columns
"""


def test_parse_and_section():
    e = W.parse(TEXT)
    assert [v for v, _ in e] == ["0.9.24", "0.9.23", "0.9.22"]
    assert W.section(e, "v0.9.23-beta.1") == "- renamed" and W.section(e, "0.9.1") == ""


def test_version_key():
    assert W.version_key("v0.9.24-beta.1") == (0, 9, 24) and W.version_key("0.9.3") < W.version_key("0.9.24")
    assert W.version_key("") == ()


def test_what_to_show_after_an_upgrade():
    e = W.parse(TEXT)
    assert [v for v, _ in W.to_show(e, "0.9.22", "0.9.24")] == ["0.9.24", "0.9.23"]
    assert W.to_show(e, "0.9.24", "0.9.24") == []  # seen it
    assert [v for v, _ in W.to_show(e, "", "0.9.24")] == ["0.9.24"]  # from before What's new existed
    assert W.to_show(e, "0.9.25", "0.9.24") == []  # went back a version


def test_the_real_file_has_this_version():
    src = Path(W.__file__).resolve().parents[1]
    version_py = (src / "version.py").read_text(encoding="utf-8")
    version = version_py.split('APP_VERSION = "')[1].split('"')[0]
    assert W.section(W.load(), version), f"add a ## {version} section to src/assets/whats_new.md"


def test_release_notes(tmp_path):
    sys.path.insert(0, str(Path(W.__file__).resolve().parents[2] / "tools"))
    import release_notes
    text = release_notes.notes("v0.9.26-beta.1")
    assert text.startswith("## What's new in 0.9.26\n") and "**To install:**" in text
    assert release_notes.notes("v0.0.1").startswith("**To install:**")
