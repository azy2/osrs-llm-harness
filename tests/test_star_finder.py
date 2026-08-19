import json

from star_finder import (
    Star,
    fetch_stars,
    filter_stars,
    parse_worlds,
    rank_stars,
    recommendation_count,
    result_payload,
)


def test_parse_and_filter_world_restrictions():
    worlds = parse_worlds([
        {"world": "301", "m": "0", "activity": "Trade - Free"},
        {"world": "302", "m": "1", "activity": ""},
        {"world": "349", "m": "1", "activity": "2000 skill total"},
        {"world": "392", "m": "", "activity": "PvP World"},
        {"world": "348", "m": "1", "activity": "PvP Arena (Legacy Duels)"},
    ])
    assert worlds[392].dangerous
    assert not worlds[348].dangerous
    stars = [
        Star(301, 9, 1, "Catherby bank"),
        Star(302, 8, 13, "Catherby bank"),
        Star(349, 7, 1, "Catherby bank"),
        Star(392, 6, 1, "Catherby bank"),
        Star(302, 5, 1, "Wilderness Resource Area", "Wildy"),
        Star(999, 4, 1, "Catherby bank"),
        Star(302, 3, 1, "Catherby bank"),
        Star(302, 9, 1, "Catherby bank"),
        Star(302, 9, 6, "Rimmington mine"),
    ]

    kept, removed = filter_stars(
        stars, worlds, total_level=1838, mining_level=87, max_age=12
    )

    assert kept == [stars[-3], stars[-1]]
    assert removed == {
        "old": 1,
        "unknown world": 1,
        "free-to-play": 1,
        "dangerous world": 1,
        "total level": 1,
        "mining level": 1,
        "wilderness": 1,
    }


def test_ranking_prefers_t3_current_location_then_balances_lifetime_and_route():
    stars = [
        Star(302, 2, 3, "Catherby bank"),
        Star(303, 1, 2, "Shilo Village gem mine"),
        Star(304, 8, 1, "Varrock east bank"),
        Star(305, 4, 1, "Rimmington mine"),
        Star(306, 3, 4, "Catherby bank"),
        Star(307, 4, 12, "Catherby bank"),
        Star(308, 9, 6, "Rimmington mine"),
        Star(309, 5, 1, "Miscellania mine (cip fairy ring)"),
        Star(310, 5, 1, "Feldip Hills (aks fairy ring)"),
    ]

    ranked = rank_stars(
        stars,
        {"x": 2804, "y": 3436},
        nearby_radius=64,
        mining_level=87,
    )

    assert [(item.star.world, item.group) for item in ranked] == [
        (307, "current location"),  # Current-location choices prefer tier.
        (306, "current location"),  # T3+ gets the nearby override.
        (304, "slow"),             # T8 slow beats low-tier easy routes.
        (310, "fast"),
        (309, "fast"),
        (308, "wait T8 (other)"),  # Imminent T8 is checked before Other.
        (302, "fast"),             # Nearby T2 gets no special override.
        (303, "fast, free"),
        (305, "other"),            # Other is now a true last resort.
    ]
    assert ranked[2].estimated_minutes == 55
    assert ranked[2].score == 48
    assert ranked[5].estimated_minutes == 55
    assert ranked[5].waiting_for_t8
    assert recommendation_count(3, ranked) == 3
    assert recommendation_count(3, [ranked[5], *ranked]) == 10
    assert recommendation_count(12, [ranked[-1], *ranked]) == 12

    account = {
        "username": "Tester",
        "skills": {"Mining": {"level": 87}, "Attack": {"level": 80}},
        "position": {"x": 2804, "y": 3436, "plane": 0},
        "last_updated": "2026-01-01T00:00:00Z",
    }
    payload = result_payload(
        account, stars, stars, {}, ranked, requested_count=3, warning=None
    )
    assert payload["account"]["mining_level"] == 87
    assert payload["account"]["total_level"] == 167
    assert payload["stars"][0]["world"] == 307
    assert payload["stars"][0]["route"] == "current location"


class _Response:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.value).encode()


def test_fetch_cache_limits_requests_and_adjusts_age(tmp_path):
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        return _Response([{
            "world": 302,
            "tier": 6,
            "time": 2,
            "loc": "Catherby bank",
            "region": "Kandarin",
        }])

    first, warning = fetch_stars(tmp_path, now=1_000, opener=opener)
    cached, warning2 = fetch_stars(tmp_path, now=1_059, opener=opener)
    refreshed, warning3 = fetch_stars(tmp_path, now=1_061, opener=opener)

    assert len(calls) == 2
    assert first[0].age == 2
    assert cached[0].age == 2
    assert refreshed[0].age == 2
    assert warning is warning2 is warning3 is None
    assert calls[0][0].get_header("Referer").endswith("shooting-stars-tracker")
