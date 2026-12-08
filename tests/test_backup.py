import json
import zipfile
from datetime import datetime

import pytest

from services import backup as B


def make_copy(root, name, settings=None, exe="n4lr_dx_client.exe", **files):
    app = root / name
    (app / "data").mkdir(parents=True)
    if exe:
        (app / exe).write_text("")
    if settings is not None:
        (app / "data" / "settings.json").write_text(json.dumps(settings))
    for n, text in files.items():
        (app / "data" / n.replace("_", ".", 1)).write_text(text)
    return app


def test_finds_previous_version_beside_this_one(tmp_path):
    old = make_copy(tmp_path, "N4LR-DX-Client-v0.9.6-beta.1-windows", {"callsign": "N4LR"})
    new = make_copy(tmp_path, "N4LR-DX-Client-v0.9.8-beta.1-windows")
    assert B.find_previous(new / "data") == old / "data"


def test_picks_most_recently_used_copy(tmp_path):
    import os
    a = make_copy(tmp_path, "v1", {"callsign": "A"})
    b = make_copy(tmp_path, "v2", {"callsign": "B"})
    os.utime(a / "data" / "settings.json", (1, 1))
    new = make_copy(tmp_path, "v3")
    assert B.find_previous(new / "data") == b / "data"


def test_looks_one_level_inside_a_sibling(tmp_path):
    old = make_copy(tmp_path / "N4LR-DX-Client-v0.9.7", "N4LR DX Client", {"callsign": "N4LR"})
    new = make_copy(tmp_path, "N4LR-DX-Client-v0.9.8")
    assert B.find_previous(new / "data") == old / "data"


def test_ignores_other_apps_and_copies_with_settings(tmp_path):
    make_copy(tmp_path, "SomeOtherApp", {"x": 1}, exe="other.exe")
    new = make_copy(tmp_path, "new")
    assert B.find_previous(new / "data") is None
    make_copy(tmp_path, "old", {"callsign": "N4LR"})
    (new / "data" / "settings.json").write_text("{}")
    assert B.find_previous(new / "data") is None  # this copy already has settings


def test_copy_previous_skips_logs(tmp_path):
    old = make_copy(tmp_path, "old", {"callsign": "N4LR"}, triggers_json="[]", cty_dat="x", app_log="no")
    new = make_copy(tmp_path, "new")
    assert sorted(B.copy_previous(old / "data", new / "data")) == ["cty.dat", "settings.json", "triggers.json"]
    assert not (new / "data" / "app.log").exists()


def test_backup_and_restore(tmp_path):
    data = make_copy(tmp_path, "app", {"callsign": "N4LR"}, triggers_json="[1]", cty_dat="x") / "data"
    dest = tmp_path / "backups"
    z = B.make_backup(data, dest, version="0.9.8", now=datetime(2026, 12, 8, 7, 45, 0))
    assert z.name == "n4lr-dx-client-backup-2026-12-08-074500.zip"
    with zipfile.ZipFile(z) as f:
        assert sorted(f.namelist()) == ["backup-info.json", "settings.json", "triggers.json"]
    [(p, info)] = B.list_backups(dest)
    assert p == z and info["callsign"] == "N4LR" and info["app_version"] == "0.9.8"

    (data / "settings.json").write_text(json.dumps({"callsign": "CHANGED"}))
    (data / "triggers.json").write_text("[2]")
    restored, safety = B.restore_backup(z, data, dest, version="0.9.8")
    assert sorted(restored) == ["settings.json", "triggers.json"]
    assert json.loads((data / "settings.json").read_text())["callsign"] == "N4LR"
    assert (data / "triggers.json").read_text() == "[1]"
    assert safety is not None and "before-restore" in safety.name
    assert B.backup_info(safety)["callsign"] == "CHANGED"
    assert len(B.list_backups(dest)) == 2


def test_restore_refuses_a_zip_without_settings(tmp_path):
    z = tmp_path / "n4lr-dx-client-backup-2026-01-01-000000.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../evil.txt", "x")
    with pytest.raises(ValueError):
        B.restore_backup(z, tmp_path / "data", tmp_path / "b")
    assert not (tmp_path / "evil.txt").exists()


def test_nothing_to_back_up(tmp_path):
    with pytest.raises(FileNotFoundError):
        B.make_backup(tmp_path, tmp_path / "b")
