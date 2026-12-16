from djdl.core.naming import clean, render


def test_invalid_windows_chars():
    assert clean('AC/DC: "Back" <In> Black?*|') == "AC_DC_ _Back_ _In_ Black___"


def test_trailing_dots_and_spaces():
    assert clean("Song...  ") == "Song"


def test_reserved_names():
    assert clean("CON") == "_CON"
    assert clean("nul.mp3") == "_nul.mp3"


def test_empty_becomes_underscore():
    assert clean("   ") == "_"


def test_length_limit():
    assert len(clean("a" * 500)) == 150


def test_template_with_version():
    assert render("{artist} - {title} ({version})", artist="Artist", title="Song", version="Extended Mix") \
        == "Artist - Song (Extended Mix)"


def test_template_without_version_leaves_no_brackets():
    assert render("{artist} - {title} ({version})", artist="Artist", title="Song", version="") == "Artist - Song"


def test_template_without_artist_leaves_no_dash():
    assert render("{artist} - {title}", artist="", title="Song") == "Song"
