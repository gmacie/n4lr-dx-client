

def test_30m_has_no_phone():
    from engine.bandplan import guess_mode, mode_group
    assert guess_mode(10135, "EN82TX<>KN02") == "DATA"  # Z62NS: not SSB
    assert mode_group(guess_mode(10145, "")) == "DIGI"
    assert guess_mode(10110, "") == "CW"
    assert guess_mode(10136, "FT8 -19 dB") == "FT8"
    assert guess_mode(14250, "") == "SSB"  # other bands unchanged



def test_a_mode_in_the_comment_wins():
    from engine.bandplan import guess_mode
    assert guess_mode(5357, "USB") == "SSB"  # a hand-typed "USB" on 60m can be phone
    assert guess_mode(5357, "") == "FT8"  # no comment: the FT8 frequency decides
