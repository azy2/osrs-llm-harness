"""osrs_math — the repeated mathematical patterns of OSRS questions.

A math engine: probability, drop rates, coupon collector, XP/levels, the
Jagex 256-fraction interpolation, tick/time conversion, and Monte Carlo
simulation. Data comes from :mod:`osrswiki` or the caller. The math modules
never fetch — the documented exceptions are the ``banking`` XP-table
fetchers (cached via osrswiki) and :class:`GIMClient`, which is a live data
client by design.

Quick tour::

    import osrs_math as m

    # Probability primitives
    m.at_least_one(1000, 1/512)        # P(>=1 whip in 1000 kills)
    m.trials_for_confidence(1/512, 0.95)

    # Drops
    m.expected_over_kills(wiki.drops('Abyssal demon'), kills=1000)
    m.expected_kills_for_item(drops, 'Abyssal whip')
    m.any_drop_probability(drops, kills=100, item_names=['Abyssal whip'])

    # Collection / coupon collector (mind the rate semantics — see collection.py)
    m.coupon_collector_expected(6, 1/192)         # uniform: rate = chance of ANY unique
    m.with_dup_protection_expected(12, 1/56)      # Moons dup protection (exact)
    m.uniques_expected_kills(drops, ['U1', 'U2']) # set completion from a drop table

    # XP & levels
    m.xp_for_level(85); m.level_for_xp(5_000_000)
    m.xp_between(72, 85); m.plan(72, 85, 50000)

    # Ticks & time
    m.per_hour(87.5, 3)                # XP/hr at 87.5 XP per 3-tick action

    # Jagex 256-fraction interpolation (farming/yield)
    m.yield_from_lives(150, 210, 99, lives=5)

    # Banking (drops → skill XP)
    m.banked_xp_from_drops(drops, xp_table, kills=320, rolls_per_kill=6)

    # Simulation harness
    res = m.simulate(one_run_fn, iterations=10000, seed=42)
    print(res.summary())

Submodules: :mod:`probability`, :mod:`drops`, :mod:`collection`,
:mod:`xp`, :mod:`ticks`, :mod:`jagex_interp`, :mod:`banking`,
:mod:`groupiron`.
"""

from __future__ import annotations

# probability
from .probability import (
    SimulationResult,
    at_least_one,
    binomial_cdf,
    binomial_pmf,
    binomial_quantile,
    binomial_sf,
    confidence_interval,
    dry_streak_prob,
    expected_trials,
    geometric_cdf,
    hypergeometric_cdf,
    hypergeometric_pmf,
    hypergeometric_sf,
    median_trials,
    negative_binomial_cdf,
    negative_binomial_mean,
    negative_binomial_quantile,
    percentile,
    simulate,
    simulate_distribution,
    stdev_trials,
    trials_for_confidence,
    trials_for_probability,
    unlucky_percentile,
    variance_trials,
)

# drops
from .drops import (
    any_drop_probability,
    avg_quantity,
    drop_summary,
    expected_gp,
    expected_kills_for_item,
    expected_over_kills,
    expected_per_kill,
    kills_for_confidence,
    parse_fraction,
    per_kill_probabilities,
    per_roll_probability,
    quantity_range,
    rolls_per_entry,
    simulate_kills,
    uniques_completion_chance,
    uniques_expected_kills,
    uniques_kills_for_confidence,
)

# collection
from .collection import (
    chance_of_count,
    compare_protection_models,
    coupon_collector_completion_chance,
    coupon_collector_distribution,
    coupon_collector_expected,
    coupon_collector_expected_duplicates,
    coupon_collector_quantile,
    coupon_collector_weighted_completion_chance,
    coupon_collector_weighted_expected,
    coupon_collector_weighted_quantile,
    expected_kills_for_all,
    expected_kills_for_any,
    expected_kills_for_subset,
    expected_trials_for_item,
    independent_any_chance,
    independent_completion_chance,
    independent_expected_trials,
    independent_trials_quantile,
    kills_for_count_confidence,
    with_dup_protection_completion_chance,
    with_dup_protection_expected,
    with_dup_protection_quantile,
)

# xp
from .xp import (
    LEVEL_92_XP,
    LEVEL_99_XP,
    MAX_LEVEL,
    XP_CAP,
    actions_to_level,
    format_hours,
    format_xp,
    hours_to_level,
    level_for_xp,
    plan,
    planning_summary,
    time_to_level,
    virtual_level_for_xp,
    xp_between,
    xp_for_level,
    xp_for_virtual_level,
    xp_progress,
    xp_remaining,
    xp_table,
)

# ticks
from .ticks import (
    TICK_SECONDS,
    TICKS_PER_HOUR,
    actions_per_hour,
    per_hour,
    seconds_to_ticks,
    ticks_to_hours,
    ticks_to_minutes,
    ticks_to_seconds,
    time_for_actions,
)

# jagex_interp
from .jagex_interp import (
    chance_to_save,
    expected_actions_until_failure,
    interp_chance,
    raw_interp,
    yield_from_lives,
)

# banking
from .banking import (
    banked_xp,
    banked_xp_from_drops,
    banked_xp_simulated,
    bone_xp_table,
    libation_xp_table,
    offering_methods,
    prayer_xp,
)

# groupiron (live player data); credentials come from the OS credential
# store via credstore (see scripts/gim_onboard.py)
from .groupiron import GIMClient, MissingCredentialsError

__all__ = [
    # probability
    "SimulationResult", "at_least_one", "binomial_cdf", "binomial_pmf",
    "binomial_quantile", "binomial_sf", "confidence_interval", "dry_streak_prob",
    "expected_trials", "geometric_cdf", "hypergeometric_cdf",
    "hypergeometric_pmf", "hypergeometric_sf", "median_trials",
    "negative_binomial_cdf", "negative_binomial_mean",
    "negative_binomial_quantile", "percentile", "simulate",
    "simulate_distribution", "stdev_trials", "trials_for_confidence",
    "trials_for_probability", "unlucky_percentile", "variance_trials",
    # drops
    "any_drop_probability", "avg_quantity", "drop_summary", "expected_gp",
    "expected_kills_for_item", "expected_over_kills", "expected_per_kill",
    "kills_for_confidence", "parse_fraction", "per_kill_probabilities",
    "per_roll_probability", "quantity_range", "rolls_per_entry",
    "simulate_kills", "uniques_completion_chance", "uniques_expected_kills",
    "uniques_kills_for_confidence",
    # collection
    "chance_of_count", "compare_protection_models",
    "coupon_collector_completion_chance", "coupon_collector_distribution",
    "coupon_collector_expected", "coupon_collector_expected_duplicates",
    "coupon_collector_quantile", "coupon_collector_weighted_completion_chance",
    "coupon_collector_weighted_expected", "coupon_collector_weighted_quantile",
    "expected_kills_for_all", "expected_kills_for_any",
    "expected_kills_for_subset", "expected_trials_for_item",
    "independent_any_chance", "independent_completion_chance",
    "independent_expected_trials", "independent_trials_quantile",
    "kills_for_count_confidence", "with_dup_protection_completion_chance",
    "with_dup_protection_expected", "with_dup_protection_quantile",
    # xp
    "LEVEL_92_XP", "LEVEL_99_XP", "MAX_LEVEL", "XP_CAP", "actions_to_level",
    "format_hours", "format_xp", "hours_to_level", "level_for_xp", "plan",
    "planning_summary", "time_to_level", "virtual_level_for_xp", "xp_between",
    "xp_for_level", "xp_for_virtual_level", "xp_progress", "xp_remaining",
    "xp_table",
    # ticks
    "TICK_SECONDS", "TICKS_PER_HOUR", "actions_per_hour", "per_hour",
    "seconds_to_ticks", "ticks_to_hours", "ticks_to_minutes",
    "ticks_to_seconds", "time_for_actions",
    # jagex_interp
    "chance_to_save", "expected_actions_until_failure", "interp_chance",
    "raw_interp", "yield_from_lives",
    # banking
    "banked_xp", "banked_xp_from_drops", "banked_xp_simulated",
    "bone_xp_table", "libation_xp_table", "offering_methods", "prayer_xp",
    # groupiron
    "GIMClient", "MissingCredentialsError",
]

__version__ = "1.1.0"
