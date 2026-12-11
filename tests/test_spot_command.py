from app.spot_command import spot_command


def test_spot_command():
    assert spot_command("14025", "k1abc", "tnx qso") == ("DX 14025.0 K1ABC tnx qso", "")
    assert spot_command("50313,0", "ve7abc/p", "") == ("DX 50313.0 VE7ABC/P", "")
    assert spot_command(" 7074.5 ", "3W9A", "  ft8   up 1  ") == ("DX 7074.5 3W9A ft8 up 1", "")
    assert spot_command("abc", "K1ABC", "")[1].startswith("Freq in kHz")
    assert spot_command("14", "K1ABC", "")[1].startswith("Freq in kHz")  # MHz by mistake
    assert spot_command("14025", "", "")[1].startswith("DX call")
    assert spot_command("14025", "HELLO", "")[1].startswith("DX call")  # no digit
    assert len(spot_command("14025", "K1ABC", "x" * 50)[0]) == len("DX 14025.0 K1ABC ") + 30
