import pytest

from services import settings


@pytest.fixture(autouse=True)
def _own_data_dir(tmp_path, monkeypatch):
    """Every test gets an empty data folder, never the real one."""
    monkeypatch.setenv("N4LR_DATA_DIR", str(tmp_path / "appdata"))
    monkeypatch.setattr(settings, "_DATA_DIR", None)
