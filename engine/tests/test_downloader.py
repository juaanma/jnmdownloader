from djdl.core.downloader import friendly, tags_from_info


def test_partial_duplicate_artists_removed():
    t = tags_from_info({"artists": ["Kevin MacLeod", "Kevin"], "track": "Song"}, {})
    assert t["artist"] == "Kevin MacLeod"
    t = tags_from_info({"artists": ["Bicep", "Hammer", "Bicep"], "track": "Song"}, {})
    assert t["artist"] == "Bicep, Hammer"


def test_title_parsed_from_video_title():
    t = tags_from_info({"title": "Fisher - Losing It (Official Video)", "uploader": "Catch & Release"}, {})
    assert (t["artist"], t["title"]) == ("Fisher", "Losing It")


def test_topic_channel_as_artist():
    t = tags_from_info({"title": "Strobe", "uploader": "deadmau5 - Topic"}, {})
    assert t["artist"] == "deadmau5"


def test_spotify_metadata_wins():
    t = tags_from_info({"title": "x - y", "uploader": "z"}, {"title": "Strobe", "artist": "deadmau5", "label": "mau5trap"})
    assert (t["artist"], t["title"], t["label"]) == ("deadmau5", "Strobe", "mau5trap")


def test_friendly_errors():
    assert friendly(Exception("ERROR: [youtube] x: Private video. Sign in")) == ("Video privado", True)
    assert friendly(Exception("HTTP Error 429: Too Many Requests"))[1] is False
    assert friendly(Exception("<urlopen error [Errno 11001] getaddrinfo failed>"))[0] == "Sin conexión a internet"
