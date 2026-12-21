from pathlib import Path

from services import settings as S


def test_override_and_cached(tmp_path, monkeypatch):
    monkeypatch.setenv("N4LR_DATA_DIR", str(tmp_path / "x"))
    monkeypatch.setattr(S, "_DATA_DIR", None)
    assert S.data_dir() == tmp_path / "x" and (tmp_path / "x").is_dir()
    monkeypatch.setenv("N4LR_DATA_DIR", str(tmp_path / "y"))
    assert S.data_dir() == tmp_path / "x"  # decided once per run


def test_built_app_uses_folder_beside_exe(monkeypatch, tmp_path):
    monkeypatch.setattr(S, "_exe_path", lambda: tmp_path / "N4LR DX Client" / "n4lr_dx_client.exe")
    assert S.portable_dir() == tmp_path / "N4LR DX Client" / "userdata"


def test_from_source_uses_project_data_folder(monkeypatch):
    monkeypatch.setattr(S, "_exe_path", lambda: Path("C:/Python313/python.exe"))
    assert S.portable_dir() == Path(S.__file__).resolve().parents[2] / "userdata"


def test_falls_back_to_appdata_when_not_writable(monkeypatch, tmp_path):
    monkeypatch.delenv("N4LR_DATA_DIR")
    monkeypatch.setattr(S, "_DATA_DIR", None)
    monkeypatch.setattr(S, "portable_dir", lambda: tmp_path / "ro")
    monkeypatch.setattr(S, "_writable", lambda d: d != tmp_path / "ro")
    monkeypatch.setattr(S, "legacy_dir", lambda: tmp_path / "legacy")
    assert S.data_dir() == tmp_path / "legacy"



def _old_copy(app):
    """A copy of 0.9.23 or earlier: your files in data\\, beside Flutter's."""
    old = app / "data"
    (old / "flutter_assets").mkdir(parents=True)
    for n in ("app.so", "icudtl.dat"):
        (old / n).write_text("flutter")
    for n in ("settings.json", "alerts.json", "watch.json", "logbook.json", "cty.dat", "app.log", "app.log.1",
              "cluster.log"):
        (old / n).write_text(n)
    (old / "history" / "watch").mkdir(parents=True)
    (old / "history" / "watch" / "3Y0J.csv").write_text("utc,call")
    return old


def test_moves_your_files_from_data_to_userdata_once(tmp_path):
    old = _old_copy(tmp_path)
    new = tmp_path / "userdata"
    moved = S.move_old_files(new)
    assert moved[-1] == "settings.json" and "history" in moved and "app.log.1" in moved
    assert (new / "settings.json").read_text() == "settings.json"
    assert (new / "history" / "watch" / "3Y0J.csv").is_file()
    assert not (old / "settings.json").exists() and not (old / "logbook.json").exists()
    # Flutter's own files stay where Flutter wants them
    assert (old / "app.so").is_file() and (old / "icudtl.dat").is_file() and (old / "flutter_assets").is_dir()
    assert S.move_old_files(new) == []  # only once


def test_no_move_when_userdata_already_has_settings(tmp_path):
    old = _old_copy(tmp_path)
    (tmp_path / "userdata").mkdir()
    (tmp_path / "userdata" / "settings.json").write_text("new")
    assert S.move_old_files(tmp_path / "userdata") == []
    assert (old / "settings.json").is_file()


def test_a_move_cut_short_is_finished_next_time(tmp_path):
    _old_copy(tmp_path)
    new = tmp_path / "userdata"
    new.mkdir()
    (new / "alerts.json").write_text("already moved")  # moved before the cut, settings.json not yet
    moved = S.move_old_files(new)
    assert "alerts.json" not in moved and "settings.json" in moved
    assert (new / "alerts.json").read_text() == "already moved"


def test_data_dir_moves_on_first_start(tmp_path, monkeypatch):
    monkeypatch.delenv("N4LR_DATA_DIR", raising=False)
    monkeypatch.setattr(S, "_DATA_DIR", None)
    _old_copy(tmp_path)
    monkeypatch.setattr(S, "portable_dir", lambda: tmp_path / "userdata")
    assert S.data_dir() == tmp_path / "userdata"
    assert (tmp_path / "userdata" / "settings.json").is_file() and "settings.json" in S.MOVED
