"""Offline tests for the herblore planner."""

from osrs_math import xp_for_level

import herb


def test_requested_potion_tier_assignments():
    assert herb.ALL_POTIONS["Toadflax"][4] == "Best"
    assert herb.ALL_POTIONS["Harralander"][4] == "Medium"
    assert herb.ALL_POTIONS["Dwarf weed"][4] == "Easy"


def test_seed_names_include_leaf_and_weed_variants():
    assert herb.normalize_seed_name("Guam seed") == "Guam leaf"
    assert herb.normalize_seed_name("Irit seed") == "Irit leaf"
    assert herb.normalize_seed_name("Ranarr seed") == "Ranarr weed"
    assert herb.normalize_seed_name("Dwarf weed seed") == "Dwarf weed"
    assert herb.normalize_seed_name("Magic seed") is None


def test_after_run_stage_keeps_initially_locked_herbs():
    scenarios = herb.calculate_scenarios(
        xp_for_level(77),
        {"Toadflax": 1},
        {"Guam leaf": 100_000},
    )
    immediate = scenarios["Hard"]["immediate"]
    after_runs = scenarios["Hard"]["after_runs"]

    assert immediate[1] == 77
    assert [row["potion"] for row in immediate[3]] == ["Saradomin brew"]
    assert after_runs[1] > immediate[1]
    assert [row["potion"] for row in after_runs[2]] == [
        "Attack potion",
        "Saradomin brew",
    ]
