"""Tests for the osrs_math library.

Pure-math tests run offline. Tests that touch ``osrswiki`` or the live GIM
API are marked and skipped when network/data is unavailable.
"""

import math

import pytest

import osrs_math as m
from osrs_math import probability as p


# ═══════════════════════════════════════════════════════════════════
# Probability
# ═══════════════════════════════════════════════════════════════════


class TestProbability:
    def test_at_least_one(self):
        assert round(m.at_least_one(1000, 1 / 512), 3) == 0.858

    def test_at_least_one_edge(self):
        assert m.at_least_one(0, 0.5) == 0.0
        assert m.at_least_one(100, 0.0) == 0.0
        assert m.at_least_one(1, 1.0) == 1.0

    def test_expected_trials(self):
        assert m.expected_trials(1 / 512) == 512.0
        assert math.isinf(m.expected_trials(0.0))

    def test_trials_for_confidence(self):
        assert m.trials_for_confidence(1 / 512, 0.95) == 1533
        assert m.median_trials(1 / 512) == 355

    def test_dry_streak(self):
        assert round(m.dry_streak_prob(2000, 1 / 512), 3) == 0.02
        assert round(m.unlucky_percentile(2000, 1 / 512), 2) == 2.0

    def test_binomial_sf_is_at_least_one(self):
        # binomial_sf(0, n, p) == at_least_one(n, p)
        for p_, n in [(1 / 512, 1000), (0.25, 10), (0.5, 100)]:
            assert abs(m.binomial_sf(0, n, p_) - m.at_least_one(n, p_)) < 1e-9

    def test_binomial_cdf_sf_sum_to_one(self):
        # cdf(k) + sf(k) = 1
        for k, n, p_ in [(3, 10, 0.3), (5, 20, 0.4), (0, 5, 0.1)]:
            assert abs(m.binomial_cdf(k, n, p_) + m.binomial_sf(k, n, p_) - 1.0) < 1e-9

    def test_negative_binomial_mean(self):
        assert m.negative_binomial_mean(3, 1 / 100) == 300.0

    def test_variance_stdev(self):
        p_ = 1 / 512
        assert abs(m.variance_trials(p_) - (1 - p_) / p_**2) < 1e-6
        assert abs(m.stdev_trials(p_) - math.sqrt(1 - p_) / p_) < 1e-6

    def test_simulate_mean(self):
        # Simulating a constant function returns that constant.
        res = m.simulate(lambda: 42.0, iterations=100, seed=1)
        assert res.mean == 42.0
        assert res.stdev == 0.0
        assert res.min == res.max == 42.0

    def test_simulate_reproducible(self):
        import random

        def roll():
            return random.random()

        r1 = m.simulate(roll, iterations=500, seed=7)
        r2 = m.simulate(roll, iterations=500, seed=7)
        assert abs(r1.mean - r2.mean) < 1e-9

    def test_simulate_summary(self):
        res = m.simulate(lambda: 10.0, iterations=50, seed=1)
        assert "mean=10.00" in res.summary()

    def test_ci(self):
        res = m.simulate(lambda: 5.0, iterations=1000, seed=1)
        lo, hi = res.ci(0.95)
        assert lo == hi == 5.0

    def test_percentile(self):
        samples = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        assert m.percentile(samples, 50) == 5.5 or m.percentile(samples, 50) == 6

    def test_binomial_quantile(self):
        assert m.binomial_quantile(1000, 1 / 512, 0.5) == 2
        assert m.binomial_quantile(1000, 1 / 512, 0.95) == 4
        # Degenerate inputs.
        assert m.binomial_quantile(0, 0.5, 0.5) == 0
        assert m.binomial_quantile(100, 0.0, 0.5) == 0
        assert m.binomial_quantile(100, 1.0, 0.5) == 100


# ═══════════════════════════════════════════════════════════════════
# Drops
# ═══════════════════════════════════════════════════════════════════


def _whip_table():
    """A small synthetic drop table for testing."""
    return [
        {"name": "Abyssal whip", "rarity_fraction": "1/512", "quantity": "1",
         "quantity_min": 1, "quantity_max": 1, "price": "150000"},
        {"name": "Black sword", "rarity_fraction": "1/64", "quantity": "1",
         "quantity_min": 1, "quantity_max": 1, "price": "1000"},
        {"name": "Coins", "rarity_fraction": "1/8", "quantity": "5–20",
         "quantity_min": 5, "quantity_max": 20, "price": "1"},
    ]


class TestDrops:
    def test_parse_fraction(self):
        assert m.parse_fraction("5/30") == (5, 30)
        assert m.parse_fraction("6 × 5/30") == (5, 30)
        assert m.parse_fraction(None) is None
        assert m.parse_fraction("garbage") is None

    def test_per_roll_probability(self):
        e = {"per_roll_fraction": "5/30"}
        assert abs(m.per_roll_probability(e) - 5 / 30) < 1e-9
        assert m.per_roll_probability({"rarity_fraction": "1/512"}) == 1 / 512
        assert m.per_roll_probability({}) is None

    def test_avg_quantity(self):
        assert m.avg_quantity({"quantity_min": 5, "quantity_max": 10}) == 7.5
        assert m.avg_quantity({"quantity": "1"}) == 1.0
        assert m.avg_quantity({"quantity": "5–20"}) == 12.5
        assert m.avg_quantity({}) == 0.0

    def test_quantity_range(self):
        assert m.quantity_range({"quantity_min": 5, "quantity_max": 10}) == (5, 10)
        assert m.quantity_range({"quantity": "5–20"}) == (5, 20)
        assert m.quantity_range({}) == (0, 0)

    def test_expected_over_kills(self):
        drops = _whip_table()
        res = m.expected_over_kills(drops, kills=1000)
        whip = [r for r in res if r["name"] == "Abyssal whip"][0]
        assert abs(whip["expected_qty"] - 1000 / 512) < 1e-6
        assert abs(whip["p_at_least_one"] - m.at_least_one(1000, 1 / 512)) < 1e-9

    def test_expected_kills_for_item(self):
        drops = _whip_table()
        assert abs(m.expected_kills_for_item(drops, "Abyssal whip") - 512) < 1e-6
        assert math.isinf(m.expected_kills_for_item(drops, "Nonexistent item"))

    def test_kills_for_confidence(self):
        drops = _whip_table()
        assert m.kills_for_confidence(drops, "Abyssal whip", 0.5) == 355

    def test_expected_gp(self):
        drops = _whip_table()
        gp = m.expected_gp(drops, kills=100)
        # whip: 100/512 * 150000 = 29296.875
        assert abs(gp["by_item"]["Abyssal whip"] - (100 / 512) * 150000) < 1e-3

    def test_expected_gp_high_alch(self):
        drops = [
            {"name": "Whip", "rarity_fraction": "1/512", "quantity_min": 1,
             "quantity_max": 1, "high_alch": "120000"},
        ]
        gp = m.expected_gp(drops, kills=512, price_field="high_alch")
        assert abs(gp["total_gp"] - 120000) < 1e-3

    def test_expected_gp_falls_back_to_high_alch(self):
        # Bucket-backed drops carry high_alch but no GE 'price'. Without the
        # fallback, expected_gp would silently return 0.
        drops = [
            {"name": "Whip", "rarity_fraction": "1/512", "quantity_min": 1,
             "quantity_max": 1, "high_alch": "120000"},
        ]
        gp = m.expected_gp(drops, kills=512)  # price_field='price' default
        assert abs(gp["total_gp"] - 120000) < 1e-3

    def test_drop_summary_total_line(self):
        drops = _whip_table()
        s = m.drop_summary(drops, kills=100)
        assert "Total expected GP" in s

    def test_simulate_kills(self):
        drops = _whip_table()
        res = m.simulate_kills(drops, kills=100, iterations=2000, seed=42)
        assert "Abyssal whip" in res
        assert res["Abyssal whip"].samples == 2000
        # Independent-rolls model: mean ≈ 100/512 ≈ 0.195. The old mutex
        # model returned ~7× this (~1.37) — guard against that regression.
        assert 0.05 < res["Abyssal whip"].mean < 0.4

    def test_expected_range_is_percentile_band(self):
        drops = _whip_table()
        res = m.expected_over_kills(drops, kills=1000)
        whip = [r for r in res if r["name"] == "Abyssal whip"][0]
        lo, hi = whip["expected_range"]
        # P(0 whips in 1000) ≈ 0.14 > 0.05, so 5th percentile count is 0;
        # 95th percentile count is 4. Each whip is qty 1.
        assert lo == 0
        assert 3 <= hi <= 5

    def test_multi_roll_entry(self):
        e = {"name": "Moon item", "rarity_fraction": "6 × 5/30", "rolls": 6,
             "per_roll_fraction": "5/30", "quantity_min": 1, "quantity_max": 1}
        assert m.rolls_per_entry(e) == 6
        assert abs(m.per_roll_probability(e) - 5 / 30) < 1e-9


# ═══════════════════════════════════════════════════════════════════
# Collection / coupon collector
# ═══════════════════════════════════════════════════════════════════


class TestCollection:
    def test_coupon_collector_expected(self):
        assert round(m.coupon_collector_expected(6, 1 / 192)) == 2822

    def test_coupon_collector_completion_chance(self):
        # At the expected value, P(complete) should be ~0.5-0.7.
        exp = m.coupon_collector_expected(6, 1 / 192)
        p = m.coupon_collector_completion_chance(6, 1 / 192, int(exp))
        assert 0.4 < p < 0.7
        # Monotonic increasing in trials.
        assert (
            m.coupon_collector_completion_chance(6, 1 / 192, 1000)
            < m.coupon_collector_completion_chance(6, 1 / 192, 5000)
        )

    def test_coupon_collector_quantile_median(self):
        med = m.coupon_collector_quantile(6, 1 / 192, 0.5)
        # Median < expected for coupon collector (right-skewed).
        assert med < m.coupon_collector_expected(6, 1 / 192)

    def test_weighted_equals_uniform(self):
        # The two coupon-collector models agree when the uniform function's
        # any-unique rate equals n * per-item rate:
        #   weighted([r]*n) == uniform(n, n*r)
        rates = [1 / 192] * 6
        weighted = m.coupon_collector_weighted_expected(rates)
        uniform = m.coupon_collector_expected(6, 6 / 192)
        assert abs(weighted - uniform) < 1e-6
        assert round(weighted) == 470

    def test_weighted_rejects_rates_summing_over_one(self):
        with pytest.raises(ValueError):
            m.coupon_collector_weighted_expected([0.6, 0.6])

    def test_expected_duplicates_matches_simulation(self):
        # At 1000 trials of (6 items, 1/192 any-unique): the per-item rate is
        # 1/1152, so E[uniques] = 6*(1-(1-1/1152)^1000) ≈ 3.48 and
        # E[drops] = 1000/192 ≈ 5.21 → duplicates ≈ 1.73 (the old formula
        # wrongly returned 0.0 here).
        d = m.coupon_collector_expected_duplicates(6, 1 / 192, at_trials=1000)
        assert abs(d - 1.726) < 0.01
        # At the expected completion point, uniques saturate at ~n.
        d2 = m.coupon_collector_expected_duplicates(6, 1 / 192)
        assert 8.5 < d2 < 10.0

    def test_expected_trials_for_item(self):
        assert m.expected_trials_for_item(2, 1 / 750) == 1500.0

    def test_chance_of_count(self):
        assert round(m.chance_of_count(2, 1500, 1 / 750, at_least=True), 3) == 0.594

    def test_kills_for_count_confidence(self):
        # Median kills for 2 sceptres should be near the expected (1500).
        k = m.kills_for_count_confidence(2, 1 / 750, 0.5)
        assert 1100 < k < 1400

    def test_with_dup_protection_expected(self):
        # Exact: NegativeBinomial mean = n/rate.
        assert m.with_dup_protection_expected(12, 1 / 56) == 672.0

    def test_with_dup_protection_completion_chance_exact(self):
        # Exact: P(Binomial(trials, rate) >= n).
        p = m.with_dup_protection_completion_chance(12, 1 / 56, 672)
        assert abs(p - m.binomial_sf(11, 672, 1 / 56)) < 1e-12

    def test_with_dup_protection_quantile_exact(self):
        assert m.with_dup_protection_quantile(12, 1 / 56, 0.95) == 1017
        assert m.with_dup_protection_quantile(12, 1 / 56, 0.5) == 654

    def test_dup_protection_beats_no_protection(self):
        cmp = m.compare_protection_models(12, 1 / 56)
        assert cmp["savings"] > 0
        assert cmp["with_protection"] < cmp["no_protection"]
        # Deterministic across calls (no simulation).
        assert m.compare_protection_models(12, 1 / 56) == cmp

    def test_independent_model(self):
        probs = [1 / 500] * 4
        # P(all by 1000) = (1-(1-1/500)^1000)^4
        expected = (1 - (1 - 1 / 500) ** 1000) ** 4
        assert abs(m.independent_completion_chance(probs, 1000) - expected) < 1e-12
        # any-chance = 1-(1-p)^4 per trial
        assert abs(m.independent_any_chance(probs) - (1 - (1 - 1 / 500) ** 4)) < 1e-12
        # Expected trials ≈ H_4/p = 2.0833*500
        assert abs(m.independent_expected_trials(probs) - 1041.12) < 0.5
        # Quantile consistent with CDF
        q = m.independent_trials_quantile(probs, 0.5)
        assert m.independent_completion_chance(probs, q) >= 0.5
        assert m.independent_completion_chance(probs, q - 1) < 0.5

    def test_expected_kills_for_any(self):
        assert abs(m.expected_kills_for_any([1 / 100, 1 / 200]) - 1 / (1 / 100 + 1 / 200)) < 1e-9


# ═══════════════════════════════════════════════════════════════════
# XP & levels
# ═══════════════════════════════════════════════════════════════════


class TestXP:
    def test_xp_for_level(self):
        assert m.xp_for_level(1) == 0
        assert m.xp_for_level(85) == 3258594
        assert m.xp_for_level(92) == 6517253
        assert m.xp_for_level(99) == 13034431

    def test_level_for_xp(self):
        assert m.level_for_xp(0) == 1
        assert m.level_for_xp(83) == 2
        assert m.level_for_xp(5_000_000) == 89
        assert m.level_for_xp(13_034_431) == 99

    def test_xp_between(self):
        assert m.xp_between(1, 99) == 13034431
        assert m.xp_between(85, 92) == 3258659
        # Direction-agnostic.
        assert m.xp_between(92, 85) == m.xp_between(85, 92)

    def test_xp_remaining(self):
        assert m.xp_remaining(5_000_000, 99) == 13034431 - 5_000_000

    def test_virtual_level(self):
        assert m.virtual_level_for_xp(13_034_431) == 99
        assert m.virtual_level_for_xp(104_273_167) == 120
        assert m.xp_for_virtual_level(120) == 104273167

    def test_plan(self):
        p = m.plan(72, 85, 50000)
        assert p["xp_needed"] == m.xp_between(72, 85)
        assert abs(p["hours"] - p["xp_needed"] / 50000) < 1e-6
        assert "72 → 85" in p["summary"]

    def test_format_xp(self):
        assert m.format_xp(13034431) == "13,034,431"

    def test_format_hours(self):
        assert m.format_hours(0.25) == "15m"
        assert m.format_hours(float("inf")) == "∞"

    def test_xp_progress(self):
        d = m.xp_progress(5_000_000, 99)
        assert d["current_level"] == 89


# ═══════════════════════════════════════════════════════════════════
# Jagex interpolation
# ═══════════════════════════════════════════════════════════════════


class TestJagexInterp:
    def test_raw_interp_endpoints(self):
        assert m.raw_interp(39, 80, 1) == 39
        assert m.raw_interp(39, 80, 99) == 80

    def test_interp_chance(self):
        assert m.interp_chance(39, 80, 99) == 80 / 256

    def test_chance_to_save_secateurs_diary(self):
        # ranarr at 99, magic secateurs (+10%), Kandarin Hard (+17)
        save = m.chance_to_save(39, 80, 99, item_bonus=0.1, flat_bonus=17)
        # low=39*1.1=42 (floor), +17=59; high=80*1.1=88,+17=105; at 99 → 105/256
        assert save == 105 / 256

    def test_yield_from_lives(self):
        # giant seaweed at 99, 5 lives: 5 / (1 - 210/256) = 5 / 0.1797 = 27.83
        assert round(m.yield_from_lives(150, 210, 99, lives=5), 1) == 27.8

    def test_expected_actions_until_failure(self):
        assert m.expected_actions_until_failure(0.5, 3) == 6.0


# ═══════════════════════════════════════════════════════════════════
# Banking (pure join)
# ═══════════════════════════════════════════════════════════════════


class TestBanking:
    def test_banked_xp(self):
        items = [
            {"name": "Dragon bones", "qty": 100},
            {"name": "Big bones", "qty": 50},
            {"name": "Unknown bones", "qty": 10},
        ]
        table = {"Dragon bones": 72.0, "Big bones": 15.0}
        res = m.banked_xp(items, table)
        assert res["total_xp"] == 100 * 72 + 50 * 15
        assert "Unknown bones" in res["unmatched"]
        assert res["by_item"]["Dragon bones"]["xp"] == 7200

    def test_banked_xp_case_insensitive(self):
        items = [{"name": "dragon bones", "qty": 100}]
        table = {"Dragon bones": 72.0}
        res = m.banked_xp(items, table)
        assert res["total_xp"] == 7200.0
        assert res["unmatched"] == []

    def test_banked_xp_tracks_unmatched_with_default(self):
        # default != 0 should still flag unmatched items.
        items = [{"name": "Dragon bones", "qty": 100}, {"name": "??", "qty": 5}]
        table = {"Dragon bones": 72.0}
        res = m.banked_xp(items, table, default=1.0)
        assert "??" in res["unmatched"]
        # The unknown item contributed default (1.0) × 5.
        assert res["total_xp"] == 100 * 72 + 5 * 1.0

    def test_banked_xp_from_drops(self):
        drops = [
            {"name": "Dragon bones", "rarity_fraction": "1/100",
             "quantity_min": 1, "quantity_max": 1},
        ]
        table = {"Dragon bones": 72.0}
        res = m.banked_xp_from_drops(drops, table, kills=100)
        assert abs(res["total_xp"] - 72.0) < 1e-6  # 100 kills * 1/100 * 72

    def test_banked_xp_simulated(self):
        drops = [
            {"name": "Dragon bones", "rarity_fraction": "1/10",
             "quantity_min": 1, "quantity_max": 1},
        ]
        table = {"Dragon bones": 72.0}
        res = m.banked_xp_simulated(drops, table, kills=100, iterations=500, seed=1)
        # Mean ≈ 720.
        assert 500 < res["total_xp_mean"] < 1000
        assert res["percentile_50"] > 0

    def test_offering_methods(self):
        methods = {x["method"]: x for x in m.offering_methods()}
        assert methods["bury"]["mult"] == 1.0
        assert methods["chaos_temple"]["bone_save"] == 0.5
        # Effective chaos temple = 3.5 / 0.5 = 7.0
        assert abs(methods["chaos_temple"]["effective_mult"] - 7.0) < 1e-6


# ═══════════════════════════════════════════════════════════════════
# Review-fix regression tests
# ═══════════════════════════════════════════════════════════════════


class TestReviewFixes:
    """Pin the bugs found in code review so they stay fixed."""

    # ── drops → collection bridge ──

    def test_per_kill_probabilities_rolls(self):
        entries = [{"name": "Fang", "per_roll_fraction": "1/1024", "rolls": 2}]
        probs = m.per_kill_probabilities(entries)
        assert abs(probs["Fang"] - (1 - (1 - 1 / 1024) ** 2)) < 1e-12

    def test_per_kill_probabilities_merges_same_name(self):
        entries = [
            {"name": "Bones", "rarity_fraction": "1/2"},
            {"name": "Bones", "rarity_fraction": "1/2"},
        ]
        probs = m.per_kill_probabilities(entries)
        assert abs(probs["Bones"] - 0.75) < 1e-12

    def test_per_kill_probabilities_unmatched_raises(self):
        entries = [{"name": "Whip", "rarity_fraction": "1/512"}]
        with pytest.raises(ValueError):
            m.per_kill_probabilities(entries, ["Tentacle"])

    def test_uniques_bridge_consistency(self):
        entries = [{"name": f"U{i}", "rarity_fraction": "1/500"} for i in range(4)]
        probs = [1 / 500] * 4
        assert abs(m.uniques_expected_kills(entries) - m.independent_expected_trials(probs)) < 1e-9
        assert abs(
            m.uniques_completion_chance(entries, 1000)
            - m.independent_completion_chance(probs, 1000)
        ) < 1e-12
        assert m.uniques_kills_for_confidence(entries, 0.5) == m.independent_trials_quantile(probs, 0.5)

    def test_any_drop_probability(self):
        entries = [
            {"name": "A", "rarity_fraction": "1/100"},
            {"name": "B", "rarity_fraction": "1/100"},
        ]
        # P(any in 1 kill) = 1 - (0.99)^2; over 10 kills = 1 - (0.99)^20
        assert abs(m.any_drop_probability(entries) - (1 - 0.99 ** 2)) < 1e-12
        assert abs(m.any_drop_probability(entries, kills=10) - (1 - 0.99 ** 20)) < 1e-12
        # item_names filters
        assert abs(
            m.any_drop_probability(entries, item_names=["A"]) - 0.01
        ) < 1e-12

    # ── banked_xp_simulated consistency ──

    def test_banked_xp_simulated_case_insensitive(self):
        drops = [{"name": "Dragon bones", "rarity_fraction": "1/1",
                  "quantity_min": 1, "quantity_max": 1}]
        table = {"dragon bones": 72.0}  # different case
        res = m.banked_xp_simulated(drops, table, kills=10, iterations=100, seed=1)
        assert res["total_xp_mean"] == 720.0  # 10 kills * 72, always
        assert res["unmatched"] == []

    def test_banked_xp_simulated_reports_unmatched(self):
        drops = [{"name": "Mystery meat", "rarity_fraction": "1/1",
                  "quantity_min": 1, "quantity_max": 1}]
        res = m.banked_xp_simulated(drops, {"Dragon bones": 72.0}, kills=5,
                                    iterations=10, seed=1)
        assert res["unmatched"] == ["Mystery meat"]
        assert res["total_xp_mean"] == 0.0

    # ── RNG state handling ──

    def test_simulate_restores_rng_state(self):
        import random
        random.seed(1234)
        expected_next = random.random()
        random.seed(1234)
        m.simulate(lambda: random.random(), iterations=100, seed=999)
        assert random.random() == expected_next  # stream undisturbed

    def test_simulate_kills_seeded_reproducible(self):
        drops = [{"name": "X", "rarity_fraction": "1/10",
                  "quantity_min": 1, "quantity_max": 5}]
        a = m.simulate_kills(drops, kills=50, iterations=200, seed=7)
        b = m.simulate_kills(drops, kills=50, iterations=200, seed=7)
        assert a["X"].mean == b["X"].mean

    # ── empty-input strictness ──

    def test_percentile_empty_raises(self):
        with pytest.raises(ValueError):
            m.percentile([], 50)

    def test_confidence_interval_empty_raises(self):
        with pytest.raises(ValueError):
            m.confidence_interval([])

    # ── deprecated alias warns ──

    def test_probability_at_least_one_deprecated(self):
        from osrs_math.drops import probability_at_least_one
        with pytest.warns(DeprecationWarning):
            probability_at_least_one(1 / 512, 1, 100)

    # ── xp fixes ──

    def test_time_to_level_actions_only_with_rate(self):
        d = m.time_to_level(0, 50, 50000)
        assert "actions" not in d  # no xp_per_action → no meaningless field
        d2 = m.time_to_level(0, 50, 50000, xp_per_action=100)
        assert d2["actions"] == math.ceil(m.xp_for_level(50) / 100)

    def test_plan_actions_with_xp_per_action(self):
        p_ = m.plan(72, 85, 50000, xp_per_action=250)
        assert p_["actions"] == math.ceil(p_["xp_needed"] / 250)
        assert "actions" not in m.plan(72, 85, 50000)

    def test_xp_table_virtual_level_deltas(self):
        rows = m.xp_table(99, 101)
        assert rows[0]["xp_for_next"] is not None  # 99 → 100 now has a delta
        assert rows[-1]["xp_for_next"] is None     # last row still None

    # ── ticks ──

    def test_ticks_helpers(self):
        assert m.TICK_SECONDS == 0.6
        assert m.ticks_to_seconds(100) == 60.0
        assert m.seconds_to_ticks(60) == 100.0
        assert m.ticks_to_hours(6000) == 1.0
        assert m.actions_per_hour(3) == 2000.0
        assert m.per_hour(87.5, 3) == 175000.0
        assert m.time_for_actions(2000, 3) == 3600.0

    # ── new probability primitives ──

    def test_hypergeometric_cdf_sf(self):
        # cdf = sum of pmfs
        manual = sum(m.hypergeometric_pmf(i, 10, 5, 50) for i in range(2))
        assert abs(m.hypergeometric_cdf(1, 10, 5, 50) - manual) < 1e-12
        assert abs(
            m.hypergeometric_sf(1, 10, 5, 50) - (1 - manual)
        ) < 1e-12

    def test_negative_binomial_quantile(self):
        q = m.negative_binomial_quantile(12, 1 / 56, 0.95)
        assert q == 1017
        # Self-consistent with the CDF
        assert m.negative_binomial_cdf(q, 12, 1 / 56) >= 0.95
        assert m.negative_binomial_cdf(q - 1, 12, 1 / 56) < 0.95

    # ── groupiron shares the canonical XP table ──

    def test_groupiron_uses_shared_xp_table(self):
        from osrs_math import groupiron
        assert groupiron.level_for_xp is m.level_for_xp

    # ── CLI fraction parsing ──

    def test_cli_frac_handles_commas(self):
        from osrs_math.cli import _frac
        assert _frac("1/512") == 1 / 512
        assert _frac("1/1,024") == 1 / 1024
        assert _frac("0.00195") == 0.00195


# ═══════════════════════════════════════════════════════════════════
# Wiki-dependent (needs network on first run; cached after)
# ═══════════════════════════════════════════════════════════════════


@pytest.fixture(scope="module")
def wiki():
    from osrswiki import Wiki
    return Wiki()


class TestBankingWiki:
    def test_prayer_xp_dragon_bury(self, wiki):
        assert m.prayer_xp("Dragon bones", "bury") == 72.0

    def test_prayer_xp_chaos_temple_save(self, wiki):
        # Dragon bones at chaos altar w/ 50% save = 72 * 7 = 504
        assert m.prayer_xp("Dragon bones", "chaos_temple", True) == 504.0

    def test_bone_xp_table_nonempty(self, wiki):
        tbl = m.bone_xp_table()
        assert "Dragon bones" in tbl
        assert tbl["Dragon bones"] == 72.0

    def test_libation_xp_table(self, wiki):
        tbl = m.libation_xp_table()
        # Keys are unblessed drop names; XP = shards × 5 (wine)
        assert tbl["Sun-kissed bones"] == 45 * 5.0
        assert tbl["Dragon bones"] == 58 * 5.0
        assert tbl["Blessed bone shards"] == 5.0
        sunfire = m.libation_xp_table(sunfire=True)
        assert sunfire["Sun-kissed bones"] == 45 * 6.0
        # Method dispatch through bone_xp_table / prayer_xp
        assert m.prayer_xp("Sun-kissed bones", "libation") == 225.0
        assert m.bone_xp_table("libation_sunfire")["Sun-kissed bones"] == 270.0


class TestDropsWiki:
    def test_expected_kills_whip(self, wiki):
        drops = wiki.drops("Abyssal demon", section="Weapons and armour")
        assert m.expected_kills_for_item(drops, "Abyssal whip") == 512.0

    def test_expected_over_kills_real_table(self, wiki):
        drops = wiki.drops("Abyssal demon", section="Weapons and armour")
        res = m.expected_over_kills(drops, kills=1000)
        whip = [r for r in res if r["name"] == "Abyssal whip"][0]
        assert abs(whip["p_at_least_one"] - m.at_least_one(1000, 1 / 512)) < 1e-6


# ═══════════════════════════════════════════════════════════════════
# GIM client (live API)
# ═══════════════════════════════════════════════════════════════════


class TestGIMClient:
    def test_player_selection_offline(self):
        """fetch() picks the configured player, skips @SHARED (no network)."""
        from osrs_math.groupiron import GIMClient
        raw = [
            {"name": "@SHARED", "skills": [0] * 23},
            {"name": "SomeoneElse", "skills": [0] * 23},
            {"name": "pocketrat", "skills": [13034431] + [0] * 22},  # case-insensitive
        ]
        # Dummy group/token: this test must pass with no credentials configured.
        c = GIMClient(group="g", token="t", player="PocketRat")
        c._fetch = lambda *a, **kw: raw
        assert c.fetch()["username"] == "pocketrat"
        # No match → explicit error naming the player
        import pytest as _pt
        c2 = GIMClient(group="g", token="t", player="Nobody")
        c2._fetch = lambda *a, **kw: raw
        with _pt.raises(ValueError, match="Nobody"):
            c2.fetch()

    def test_parse_current_stats_schema(self):
        from osrs_math.groupiron import GIMClient
        assert GIMClient._parse_stats([78, 78, 63, 63, 4799, 42, 421]) == {
            "hp": 78, "hp_max": 78,
            "prayer": 63, "prayer_max": 63,
            "world": 4799, "energy": 42,
        }

    def test_parse_legacy_stats_schema(self):
        from osrs_math.groupiron import GIMClient
        assert GIMClient._parse_stats([70, 55, 80, 301]) == {
            "hp": 70, "hp_max": None,
            "prayer": 55, "prayer_max": None,
            "energy": 80, "world": 301,
        }

    def test_skill_live(self):
        c = m.GIMClient()
        result = c.skill("magic")
        assert "Magic" in result and "Level" in result

    def test_quest_summary_live(self):
        c = m.GIMClient()
        result = c.quest()
        assert "completed" in result

    # ── Achievement Diary decoder (deterministic, no network) ──

    def test_decode_bit_check(self):
        """Setting bit 0 of varp[0] completes Ardougne Easy task 0."""
        from osrs_math.groupiron import GIMClient
        varps = [0] * 64
        varps[0] = 1 << 0            # Ardougne Easy[0]
        varps[0] |= 1 << 13          # Ardougne Medium[0]
        d = GIMClient._decode_diaries(varps)
        assert d["Ardougne"]["Easy"][0] is True
        assert d["Ardougne"]["Medium"][0] is True
        # untouched bit -> not done
        assert d["Ardougne"]["Easy"][1] is False

    def test_decode_negative_varp_is_unsigned(self):
        """-4195593 must be treated as uint32 (JS >>> semantics)."""
        from osrs_math.groupiron import GIMClient
        v = -4195593 & 0xFFFFFFFF
        assert GIMClient._uint32(-4195593) == v == 0xFFBFFAF7
        # bit set in the high (sign) region should read as set, not negative
        varps = [0] * 64
        varps[6] = 1 << 31   # Fremennik Elite[0] = bit(6,31)
        d = GIMClient._decode_diaries(varps)
        # Fremennik Elite[0] reads bit 31 of varp[6] — must be True
        assert d["Fremennik"]["Elite"][0] is True
        # and a low bit of the same varp stays False (sanity)
        assert d["Fremennik"]["Easy"][0] is False

    def test_decode_eq_check_karamja(self):
        """Karamja uses exact-value comparisons, not bit tests."""
        from osrs_math.groupiron import GIMClient
        varps = [0] * 64
        varps[23] = 5    # Karamja Easy[0]
        varps[24] = 1    # Karamja Easy[1]
        varps[30] = 5    # Karamja Easy[7]
        d = GIMClient._decode_diaries(varps)
        assert d["Karamja"]["Easy"][0] is True
        assert d["Karamja"]["Easy"][1] is True
        assert d["Karamja"]["Easy"][7] is True
        # a slot we left at 0 is not complete (eq 1 / eq 5)
        assert d["Karamja"]["Easy"][2] is False

    def test_decode_or_check_desert(self):
        """Desert Medium has an OR(b2.22, b3.9) task."""
        from osrs_math.groupiron import GIMClient
        # set only bit 9 of varp[3] — the OR task should still be done
        varps = [0] * 64
        varps[3] = 1 << 9
        d = GIMClient._decode_diaries(varps)
        # Desert Medium checks: 9 bits(2,...) + [OR] + 1 bit(2,23) → OR is index 10
        assert d["Desert"]["Medium"][10] is True
        # And the plain-bit neighbours are false
        assert d["Desert"]["Medium"][0] is False

    def test_diary_summary_live(self):
        """Live summary names all 12 regions and counts tiers."""
        c = m.GIMClient()
        out = c.diary()
        assert out.startswith("Diaries:")
        assert "tiers complete" in out
        for r in ["Ardougne", "Karamja", "Kourend & Kebos", "Wilderness"]:
            assert r in out

    def test_diary_region_query_lists_incomplete_tasks_live(self):
        """A region query lists incomplete task labels for non-complete tiers.

        Account-agnostic: picks a region the summary shows as incomplete
        (asserting a fixed region would couple the test to one player's
        progress).
        """
        import pytest as _pt
        c = m.GIMClient()
        summary = c.diary()
        # Region lines are "  {region:24} {✓/✗ marks}"; ✗ marks an incomplete tier.
        line = next((ln for ln in summary.splitlines()[1:] if "✗" in ln), None)
        if line is None:
            _pt.skip("account has every diary tier complete — nothing to list")
        region = line[:26].strip()
        out = c.diary(region)
        assert region in out
        # incomplete tasks are bulleted by label
        assert "•" in out
