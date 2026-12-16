from djdl.core import matcher
from djdl.core.spotify import split_version


def target(title, artist, version="", duration=372.0):
    return {"title": title, "artist": artist, "version": version, "duration": duration, "isrc": None,
            "full": f"{title} {version}".strip()}


def cand(title, channel, duration=372.0, source="youtube"):
    return {"url": f"https://youtube.com/watch?v={abs(hash(title + channel))}", "title": title, "channel": channel,
            "duration": duration, "source": source}


T = target("Strobe", "deadmau5", "Extended Mix", 372)


def test_exact_official_beats_everything():
    ranked = matcher.rank(T, [
        cand("Strobe (Radio Edit)", "deadmau5", 200),
        cand("Strobe (Extended Mix)", "deadmau5 - Topic", 372),
        cand("Strobe (Extended Mix) LIVE", "fan", 372),
    ])
    assert ranked[0]["channel"] == "deadmau5 - Topic"
    assert ranked[0]["score"] >= 90


def test_duration_more_than_5s_off_is_discarded():
    assert matcher.score(T, cand("Strobe (Extended Mix)", "deadmau5", 380)) is None


def test_unwanted_versions_penalized():
    good = matcher.score(T, cand("deadmau5 - Strobe (Extended Mix)", "Some Channel", 372))
    for bad in ("sped up", "nightcore", "slowed", "karaoke", "8D", "cover", "live", "reaction"):
        assert matcher.score(T, cand(f"deadmau5 - Strobe (Extended Mix) {bad}", "Some Channel", 372)) < good - 20


def test_unwanted_word_allowed_when_original_has_it():
    t = target("Song", "Artist", "Live at Brixton", 300)
    assert matcher.score(t, cand("Artist - Song (Live at Brixton)", "Artist", 300)) >= 80


def test_wrong_mix_name_penalized():
    radio = matcher.score(T, cand("deadmau5 - Strobe (Radio Edit)", "deadmau5", 372))
    ext = matcher.score(T, cand("deadmau5 - Strobe (Extended Mix)", "deadmau5", 372))
    assert ext - radio >= 20


def test_remix_requested_vs_original():
    t = target("Song", "Artist", "Someone Remix", 300)
    remix = matcher.score(t, cand("Artist - Song (Someone Remix)", "Artist", 300))
    original = matcher.score(t, cand("Artist - Song", "Artist", 300))
    assert remix > original + 15


def test_wrong_artist_scores_low():
    assert matcher.score(T, cand("Strobe (Extended Mix)", "Random Band", 372)) < 75


def test_text_search_target():
    t = matcher.target_from({"title": "Fisher - Losing It", "artist": "", "meta": {}, "duration": None})
    assert (t["artist"], t["title"]) == ("Fisher", "Losing It")


def test_match_threshold_sends_to_review(monkeypatch):
    monkeypatch.setattr(matcher, "_ytmusic", lambda q, isrc_hit=False: [cand("Other Song", "Other", 372, "ytmusic")])
    monkeypatch.setattr(matcher, "_youtube", lambda q: [cand("Another", "Nobody", 372)])
    entry = {"title": "Strobe - Extended Mix", "artist": "deadmau5", "duration": 372,
             "meta": {"title": "Strobe", "version": "Extended Mix", "artist": "deadmau5"}}
    r = matcher.match(entry, 75)
    assert r["best"] is None and len(r["candidates"]) == 2


def test_split_version():
    assert split_version("Strobe - Extended Mix") == ("Strobe", "Extended Mix")
    assert split_version("Opus - Radio Edit") == ("Opus", "Radio Edit")
    assert split_version("Song - Someone Remix") == ("Song", "Someone Remix")
    assert split_version("Song (VIP)") == ("Song", "VIP")
    assert split_version("Song - 2011 Remaster") == ("Song", "2011 Remaster")
    assert split_version("Love - Hate") == ("Love - Hate", "")
