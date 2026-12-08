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
    assert S.portable_dir() == tmp_path / "N4LR DX Client" / "data"


def test_from_source_uses_project_data_folder(monkeypatch):
    monkeypatch.setattr(S, "_exe_path", lambda: Path("C:/Python313/python.exe"))
    assert S.portable_dir() == Path(S.__file__).resolve().parents[2] / "data"


def test_falls_back_to_appdata_when_not_writable(monkeypatch, tmp_path):
    monkeypatch.delenv("N4LR_DATA_DIR")
    monkeypatch.setattr(S, "_DATA_DIR", None)
    monkeypatch.setattr(S, "portable_dir", lambda: tmp_path / "ro")
    monkeypatch.setattr(S, "_writable", lambda d: d != tmp_path / "ro")
    monkeypatch.setattr(S, "legacy_dir", lambda: tmp_path / "legacy")
    assert S.data_dir() == tmp_path / "legacy"
