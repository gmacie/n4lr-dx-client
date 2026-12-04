from services.settings import Settings


def test_command_history_newest_first_no_repeats_max_10(tmp_path):
    s = Settings()
    for i in range(12):
        s.remember_command(f"sh/dx {i}")
    s.remember_command("SH/DX 5")  # repeat (any case) moves to the top
    s.remember_command("   ")
    assert s.command_history[0] == "SH/DX 5"
    assert len(s.command_history) == 10
    assert sum(c.upper() == "SH/DX 5" for c in s.command_history) == 1
    s.save(tmp_path / "s.json")
    assert Settings.load(tmp_path / "s.json").command_history == s.command_history
