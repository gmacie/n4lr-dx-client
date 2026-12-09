from app import band_colors as BC


def test_sixteen_colours_plus_normal():
    assert len(BC.PALETTE) == 16
    assert BC.NAMES[0] == BC.NORMAL


def test_clean_drops_unknown_and_normal():
    assert BC.clean({"20m": "Blue", "40m": "Normal", "80m": "Chartreuse", 5: "Red"}) == {"20m": "Blue"}


def test_shades_per_theme_and_shared_colours():
    choices = {"20m": "Blue", "15m": "Blue"}
    dark, light = BC.text_colors(choices, False), BC.text_colors(choices, True)
    assert dark["20m"] == dark["15m"] == BC.PALETTE["Blue"][0]
    assert light["20m"] == BC.PALETTE["Blue"][1]
    assert BC.hex_for(BC.NORMAL, True) is None
