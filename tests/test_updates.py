from services import updates as U


def test_version_order():
    v = U.version_tuple
    assert v("v0.8.2-beta.1") < v("v0.8.2-beta.2") < v("v0.8.2") < v("v0.8.10-beta.1")
    assert v("0.8.2")[:3] == (0, 8, 2)


def test_newest_includes_prereleases_and_skips_drafts():
    rels = [
        {"tag_name": "v0.8.1-beta.1", "html_url": "u1", "published_at": "2026-12-05T13:00:00Z", "prerelease": True},
        {"tag_name": "v0.8.2-beta.1", "html_url": "u2", "published_at": "2026-12-05T17:00:00Z", "prerelease": True},
        {"tag_name": "v0.9.0-beta.1", "html_url": "u3", "draft": True},
        {"tag_name": "v0.7.0-beta.1", "html_url": "u4", "published_at": "2026-12-03T01:00:00Z", "prerelease": True},
    ]
    r = U.newest(rels)
    assert (r.tag, r.url, r.published) == ("v0.8.2-beta.1", "u2", "2026-12-05")


def test_is_newer_compares_version_numbers():
    rel = U.Release("v0.8.2-beta.1", "u", "2026-12-05", True)
    assert not U.is_newer(rel, "0.8.2")
    assert U.is_newer(rel, "0.8.1")
    assert not U.is_newer(rel, "0.9.0")
    assert not U.is_newer(None, "0.8.1")
