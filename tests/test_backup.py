import json
import os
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


def test_lists_every_earlier_copy_newest_first(tmp_path):
    import os
    a = make_copy(tmp_path, "v1", {"callsign": "A"})
    b = make_copy(tmp_path, "v2", {"callsign": "B"})
    os.utime(a / "data" / "settings.json", (1, 1))
    new = make_copy(tmp_path, "v3")
    assert B.find_previous_all(new / "data") == [b / "data", a / "data"]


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
    # (an older copy's triggers.json is copied as is; the app splits it on start)
    assert not (new / "data" / "app.log").exists()


def _new_layout(data):
    from app.starter_triggers import starter_triggers
    from services import userfiles as U
    from app import watchlist as W
    trig = starter_triggers()
    trig = [W.with_entries(t, [{"call": "3Y0J"}, {"call": "VP8PJ", "bands": ["20m"]}]) if t.id == "watch" else t
            for t in trig]
    U.save_alerts_and_watch(data, trig)
    U.save_blocks(data, {"calls": ["K1ABC"], "spotters": ["W1XX-#"], "nodes": []})


def test_backup_and_restore(tmp_path):
    data = make_copy(tmp_path, "app", {"callsign": "N4LR"}, cty_dat="x") / "data"
    _new_layout(data)
    dest = tmp_path / "backups"
    z = B.make_backup(data, dest, version="0.9.13", now=datetime(2026, 12, 8, 7, 45, 0))
    assert z.name == "n4lr-dx-client-backup-2026-12-08-074500.zip"
    with zipfile.ZipFile(z) as f:
        assert sorted(f.namelist()) == ["alerts.json", "backup-info.json", "blocks.json", "settings.json",
                                        "watch.json"]
    [(p, info)] = B.list_backups(dest)
    assert p == z and info["callsign"] == "N4LR" and info["app_version"] == "0.9.13"
    assert info["parts"] == {"settings": "N4LR", "alerts": "0 of your own, plus the built-in ones",
                             "watch": "2 calls", "blocks": "2 entries"}

    (data / "settings.json").write_text(json.dumps({"callsign": "CHANGED"}))
    (data / "blocks.json").write_text(json.dumps({"calls": [], "spotters": [], "nodes": []}))
    restored, safety = B.restore_backup(z, data, dest, version="0.9.13")
    assert restored == ["settings", "alerts", "watch", "blocks"]
    assert json.loads((data / "settings.json").read_text())["callsign"] == "N4LR"
    assert json.loads((data / "blocks.json").read_text())["calls"] == ["K1ABC"]
    assert safety is not None and "before-restore" in safety.name
    assert B.backup_info(safety)["callsign"] == "CHANGED"
    assert len(B.list_backups(dest)) == 2


def test_restore_just_one_part(tmp_path):
    data = make_copy(tmp_path, "app", {"callsign": "N4LR"}) / "data"
    _new_layout(data)
    z = B.make_backup(data, tmp_path / "b")
    (data / "settings.json").write_text(json.dumps({"callsign": "KEEP"}))
    (data / "blocks.json").write_text(json.dumps({"calls": [], "spotters": [], "nodes": []}))
    restored, _ = B.restore_backup(z, data, tmp_path / "b", parts=["blocks"])
    assert restored == ["blocks"]
    assert json.loads((data / "blocks.json").read_text())["calls"] == ["K1ABC"]
    assert json.loads((data / "settings.json").read_text())["callsign"] == "KEEP"  # untouched


def test_restore_an_old_backup_part_by_part(tmp_path):
    """A 0.9.8-0.9.12 backup: triggers.json, block list inside settings.json."""
    from services import userfiles as U
    from engine import load_triggers
    old = tmp_path / "old"
    old.mkdir()
    _new_layout(old)
    trig = U.load_alerts_and_watch(old)
    from engine import save_triggers
    save_triggers(old / "triggers.json", trig)
    (old / "settings.json").write_text(json.dumps({"callsign": "N4LR", "blocklist": {"calls": ["K1ABC"]}}))
    z = tmp_path / "n4lr-dx-client-backup-2026-12-01-120000.zip"
    with zipfile.ZipFile(z, "w") as f:
        for n in ("triggers.json", "settings.json"):
            f.write(old / n, n)
    assert set(B.backup_info(z)["parts"]) == {"settings", "alerts", "watch", "blocks"}

    data = tmp_path / "data"
    data.mkdir()
    (data / "settings.json").write_text(json.dumps({"callsign": "N4LR"}))
    restored, _ = B.restore_backup(z, data, tmp_path / "b")
    assert restored == ["settings", "alerts", "watch", "blocks"]
    assert "blocklist" not in json.loads((data / "settings.json").read_text())
    assert json.loads((data / "blocks.json").read_text())["calls"] == ["K1ABC"]
    watch = json.loads((data / "watch.json").read_text())["watch"]
    assert [e["call"] for e in watch] == ["3Y0J", "VP8PJ"]
    assert not (data / "triggers.json").exists()
    assert [t.id for t in load_triggers(data / "alerts.json")]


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


def test_finds_the_copy_it_was_unzipped_into(tmp_path):
    # Windows' Extract All added the zip's name: the new copy sits inside the old one
    old = make_copy(tmp_path, "LRspots", {"callsign": "N4LR"})
    new = make_copy(old, "N4LR-DX-Client-v0.9.20-beta.1-windows")
    assert B.find_previous_all(new / "data") == [old / "data"]


def test_old_and_new_exe_names_are_both_copies_of_the_app(tmp_path):
    for exe in ("lrspots.exe", "n4lr-dx-client.exe"):
        d = tmp_path / exe.split(".")[0]
        (d / "data").mkdir(parents=True)
        (d / exe).write_bytes(b"")
        assert B._is_app_folder(d)
    other = tmp_path / "other"
    other.mkdir()
    (other / "wsjtx.exe").write_bytes(b"")
    assert not B._is_app_folder(other)



def test_finds_earlier_copies_in_userdata_or_data(tmp_path):
    old = make_copy(tmp_path, "LRspots-0.9.23", {"callsign": "N4LR"}, exe="n4lr-dx-client.exe")  # data\\
    newer = tmp_path / "LRspots-0.9.24"
    (newer / "userdata").mkdir(parents=True)
    (newer / "lrspots.exe").write_text("")
    (newer / "userdata" / "settings.json").write_text('{"callsign": "N4LR"}')
    os.utime(old / "data" / "settings.json", (1, 1))
    new = make_copy(tmp_path, "LRspots-0.9.25", exe="lrspots.exe")
    assert B.find_previous_all(new / "userdata") == [newer / "userdata", old / "data"]
    assert B.user_folder_of(newer) == newer / "userdata" and B.user_folder_of(old) == old / "data"


def test_copy_previous_brings_the_spot_history(tmp_path):
    old = make_copy(tmp_path, "old", {"callsign": "N4LR"})
    (old / "data" / "history" / "watch").mkdir(parents=True)
    (old / "data" / "history" / "watch" / "3Y0J.csv").write_text("utc,call")
    copied = B.copy_previous(old / "data", tmp_path / "new" / "userdata")
    assert "history" in copied and (tmp_path / "new" / "userdata" / "history" / "watch" / "3Y0J.csv").is_file()
