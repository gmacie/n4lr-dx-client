"""0.9.13: alerts, watch list and block list in files of their own."""

import json

from app import watchlist as W
from app.runtime import load_runtime
from app.starter_triggers import starter_triggers
from engine import load_triggers, save_triggers
from services import userfiles as U


def _old_folder(folder):
    """A data folder as 0.9.12 left it."""
    trig = [W.with_entries(t, [{"call": "3Y0J"}, {"call": "VP8PJ", "bands": ["20m"]}]) if t.id == "watch" else t
            for t in starter_triggers()]
    save_triggers(folder / "triggers.json", trig)
    (folder / "settings.json").write_text(json.dumps({
        "callsign": "N4LR-22", "blocklist": {"calls": ["K1ABC"], "spotters": [], "nodes": ["DB0XX"]}}))


def test_first_start_splits_the_old_files(tmp_path, monkeypatch):
    monkeypatch.setenv("N4LR_BACKUP_DIR", str(tmp_path / "backups"))
    data = tmp_path / "data"
    data.mkdir()
    _old_folder(data)
    rt = load_runtime(data)
    assert not (data / "triggers.json").exists()
    assert (data / "alerts.json").exists() and (data / "watch.json").exists() and (data / "blocks.json").exists()
    assert "blocklist" not in json.loads((data / "settings.json").read_text())
    assert rt.settings.callsign == "N4LR-22"
    assert rt.blocks["calls"] == ["K1ABC"] and rt.blocks["nodes"] == ["DB0XX"]
    watch = next(t for t in rt.triggers if t.id == "watch")
    assert [e["call"] for e in W.entries_of(watch)] == ["3Y0J", "VP8PJ"]
    # alerts.json itself holds no calls: those are in watch.json
    on_disk = next(t for t in load_triggers(data / "alerts.json") if t.id == "watch")
    assert W.entries_of(on_disk) == []
    # a safety backup of the old layout was made first
    assert any("before-0.9.13" in p.name for p in (tmp_path / "backups").iterdir())


def test_saving_writes_the_separate_files(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    rt = load_runtime(data)  # a fresh folder: starter alerts
    trig = [W.with_entries(t, [{"call": "P5RS7"}]) if t.id == "watch" else t for t in rt.triggers]
    rt.save_triggers(trig)
    rt.save_blocks({"calls": ["N0CALL"], "spotters": [], "nodes": []})
    assert json.loads((data / "watch.json").read_text())["watch"] == [{"call": "P5RS7"}]
    again = load_runtime(data)
    assert [e["call"] for e in W.entries_of(next(t for t in again.triggers if t.id == "watch"))] == ["P5RS7"]
    assert again.blocks["calls"] == ["N0CALL"]
    assert not (data / "triggers.json").exists()


def test_already_split_folder_is_left_alone(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    load_runtime(data)
    assert not U.needs_migration(data)
