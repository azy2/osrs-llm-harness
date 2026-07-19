"""Uniques, sets & duplicate mechanics — the coupon collector problem.

The generalization of Barrows (collect all 6 armor pieces), Moons (collect
all 12 uniques with duplicate protection), and any future boss with a fixed
unique set.

⚠️  RATE SEMANTICS — read before calling anything in this module. There are
three models, and picking the wrong one multiplies your answer by ~N:

1. **Uniform coupon collector** (``coupon_collector_*``): ``any_unique_rate``
   is the per-trial chance of getting *a* unique AT ALL; which unique you get
   is then uniform among the set. Per-item rate = ``any_unique_rate / n``.

2. **Weighted coupon collector** (``coupon_collector_weighted_*``):
   ``rates[i]`` is the per-trial rate of item ``i`` specifically, and at most
   one item can drop per trial (mutually exclusive). Requires
   ``sum(rates) <= 1``.

   The two agree when ``any_unique_rate == n * per_item_rate``:
   ``coupon_collector_expected(6, 6/192) == coupon_collector_weighted_expected([1/192]*6)``.

3. **Independent model** (``independent_*``): each item drops independently
   per trial at its own probability — the right model for *per-kill*
   probabilities taken from a drop table (a kill can drop several uniques or
   none). Use :func:`osrs_math.per_kill_probabilities` to build the inputs.

Duplicate protection (``with_dup_protection_*``) is exact, not simulated:
with protection each unique arrives at the same rate regardless of how many
you own, so completion time is exactly NegativeBinomial(n, rate).
"""

from __future__ import annotations

import math
from itertools import combinations

from . import probability as _p


# ═══════════════════════════════════════════════════════════════════
# Uniform coupon collector (all items same rate)
# ═══════════════════════════════════════════════════════════════════


def _harmonic(n: int) -> float:
    """The n-th harmonic number H_n = 1 + 1/2 + ... + 1/n."""
    return sum(1.0 / k for k in range(1, n + 1))


def coupon_collector_expected(num_items: int, any_unique_rate: float) -> float:
    """Expected trials to collect ALL ``num_items`` unique items.

    Model: each trial, with probability ``any_unique_rate`` you receive A
    unique, uniformly random among the ``num_items`` (duplicates possible).
    ``any_unique_rate`` is the chance of getting ANY unique — NOT the
    per-item rate. If each item drops at per-item rate ``r`` (mutex model),
    call this as ``coupon_collector_expected(n, n * r)``.

    Harmonic series: ``(num_items / any_unique_rate) * H_n``.

    >>> round(coupon_collector_expected(6, 1/192))
    2822
    """
    if num_items <= 0 or any_unique_rate <= 0:
        return float("inf")
    return (num_items / any_unique_rate) * _harmonic(num_items)


def coupon_collector_completion_chance(num_items: int, any_unique_rate: float, trials: int) -> float:
    """P(all ``num_items`` collected after ``trials`` trials).

    Same model as :func:`coupon_collector_expected`: ``any_unique_rate`` is
    the per-trial chance of ANY unique (per-item rate = rate / n). Uses the
    inclusion-exclusion coupon-collector formula:
    ``P(all) = sum_k (-1)^k C(n,k) (1 - k*rate/n)^trials``.

    >>> round(coupon_collector_completion_chance(6, 1/192, 5000), 3)
    0.924
    """
    if num_items <= 0:
        return 1.0
    if any_unique_rate <= 0 or trials <= 0:
        return 0.0
    n = num_items
    p = 0.0
    for k in range(n + 1):
        base = 1.0 - k * any_unique_rate / n
        if base <= 0:
            # base^trials -> 0 for base <= 0; only k=0 (base=1) contributes.
            if k == 0:
                p += math.comb(n, k)
            continue
        term = math.comb(n, k) * (base ** trials)
        p += term if k % 2 == 0 else -term
    return max(0.0, min(1.0, p))


def coupon_collector_quantile(num_items: int, any_unique_rate: float, q: float = 0.5) -> int | float:
    """Trials for q-probability (0-1) of completion.

    Returns ``math.inf`` if the set can never be completed (rate <= 0).

    Uses the CDF (``completion_chance``) and walks upward.
    """
    if num_items <= 0:
        return 0
    if any_unique_rate <= 0:
        return math.inf
    # Start near the expected value and search outward.
    expected = coupon_collector_expected(num_items, any_unique_rate)
    lo = max(1, int(expected * 0.1))
    hi = max(10, int(expected * 5))
    # Binary search on the monotonic CDF.
    while coupon_collector_completion_chance(num_items, any_unique_rate, lo) >= q and lo > 1:
        lo = max(1, lo // 2)
    while coupon_collector_completion_chance(num_items, any_unique_rate, hi) < q:
        hi = int(hi * 1.5)
        if hi > 10**8:
            return math.inf
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if coupon_collector_completion_chance(num_items, any_unique_rate, mid) >= q:
            hi = mid
        else:
            lo = mid
    return hi


def coupon_collector_distribution(
    num_items: int, any_unique_rate: float, max_trials: int = 10000
) -> dict[int, float]:
    """Full CDF: ``{trials: P(complete by trial N)}``.

    For answering 'what % of players finish in N chests?' and plotting.
    """
    dist = {}
    for t in range(1, max_trials + 1):
        p = coupon_collector_completion_chance(num_items, any_unique_rate, t)
        dist[t] = p
        if p >= 0.9999:
            break
    return dist


def coupon_collector_expected_duplicates(
    num_items: int, any_unique_rate: float, at_trials: int | None = None
) -> float:
    """Expected number of duplicate uniques dropped before/by a point.

    If ``at_trials`` is None: duplicates at the expected completion point.
    If ``at_trials`` given: duplicates by that trial count.

    Same model as :func:`coupon_collector_expected`: ``any_unique_rate`` is
    the per-trial chance of ANY unique, so the per-item rate is
    ``any_unique_rate / num_items`` and P(a specific item is owned by trial
    t) = ``1 - (1 - rate/n)^t``.

    >>> round(coupon_collector_expected_duplicates(6, 1/192), 1)
    9.2
    """
    if num_items <= 0 or any_unique_rate <= 0:
        return 0.0
    if at_trials is None:
        at_trials = int(coupon_collector_expected(num_items, any_unique_rate))
    expected_drops = any_unique_rate * at_trials
    per_item_rate = any_unique_rate / num_items
    expected_uniques = num_items * (1.0 - (1.0 - per_item_rate) ** at_trials)
    return max(0.0, expected_drops - expected_uniques)


# ═══════════════════════════════════════════════════════════════════
# Weighted coupon collector (per-item rates, mutually exclusive per trial)
# ═══════════════════════════════════════════════════════════════════


def _validate_mutex_rates(rates: list[float]) -> None:
    """The mutex model (at most one item per trial) requires sum(rates) <= 1."""
    if sum(rates) > 1.0 + 1e-9:
        raise ValueError(
            f"Weighted coupon collector is a mutually-exclusive model: "
            f"sum(rates) must be <= 1, got {sum(rates):.4f}. If items drop "
            f"independently per trial, use the independent_* functions instead."
        )


def coupon_collector_weighted_expected(rates: list[float]) -> float:
    """Expected trials to collect all items when each has its own rate.

    Model: at most one item drops per trial; item ``i`` drops with
    probability ``rates[i]`` (so ``sum(rates)`` = chance of ANY unique).
    For the equivalent uniform call, see :func:`coupon_collector_expected`:
    ``coupon_collector_expected(n, n*r) == coupon_collector_weighted_expected([r]*n)``.

    Uses inclusion-exclusion over all subsets.

    >>> round(coupon_collector_weighted_expected([1/192]*6))
    470
    """
    if not rates:
        return 0.0
    if any(r <= 0 for r in rates):
        return float("inf")
    _validate_mutex_rates(rates)
    # E[T] = integral_0^inf (1 - prod_i (1 - e^{-r_i t})) dt
    # = sum over nonempty subsets S of (-1)^(|S|+1) / sum(r_i in S)
    n = len(rates)
    total = 0.0
    for k in range(1, n + 1):
        for subset in combinations(rates, k):
            rate_sum = sum(subset)
            if rate_sum > 0:
                term = 1.0 / rate_sum
                total += term if k % 2 == 1 else -term
    return total


def coupon_collector_weighted_completion_chance(rates: list[float], trials: int) -> float:
    """P(all items collected after ``trials`` trials), weighted variant.

    Same mutex model as :func:`coupon_collector_weighted_expected`.
    Uses inclusion-exclusion:
    ``P(all) = sum_S (-1)^|S| (1 - sum_{i in S} r_i)^trials``.

    >>> round(coupon_collector_weighted_completion_chance([1/192]*6, 1000), 3)
    0.968
    """
    if not rates:
        return 1.0
    if trials <= 0:
        return 0.0
    _validate_mutex_rates(rates)
    n = len(rates)
    p = 0.0
    for k in range(n + 1):
        for subset in combinations(rates, k):
            rate_sum = sum(subset)
            base = 1.0 - rate_sum
            if base <= 0:
                term = 1.0 if k == 0 else 0.0
            else:
                term = base ** trials
            p += term if k % 2 == 0 else -term
    return max(0.0, min(1.0, p))


def coupon_collector_weighted_quantile(rates: list[float], q: float = 0.5) -> int | float:
    """Trials for q-probability of completion, weighted variant."""
    if not rates:
        return 0
    if any(r <= 0 for r in rates):
        return math.inf
    _validate_mutex_rates(rates)
    expected = coupon_collector_weighted_expected(rates)
    lo = max(1, int(expected * 0.1))
    hi = max(10, int(expected * 5))
    while coupon_collector_weighted_completion_chance(rates, lo) >= q and lo > 1:
        lo = max(1, lo // 2)
    while coupon_collector_weighted_completion_chance(rates, hi) < q:
        hi = int(hi * 1.5)
        if hi > 10**8:
            return math.inf
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if coupon_collector_weighted_completion_chance(rates, mid) >= q:
            hi = mid
        else:
            lo = mid
    return hi


# ═══════════════════════════════════════════════════════════════════
# Independent model (per-trial independent drop chances)
# ═══════════════════════════════════════════════════════════════════


def independent_completion_chance(per_trial_probs: list[float], trials: int) -> float:
    """P(all items collected after ``trials`` trials), independent model.

    Model: each trial, item ``i`` drops independently with probability
    ``per_trial_probs[i]`` (a single trial CAN yield several items). This is
    the right model for per-kill probabilities from a drop table — see
    :func:`osrs_math.per_kill_probabilities`.

    Exact: ``prod_i (1 - (1 - p_i)^trials)``.

    >>> round(independent_completion_chance([1/500]*4, 1000), 3)
    0.56
    """
    if not per_trial_probs:
        return 1.0
    if trials <= 0:
        return 0.0
    prod = 1.0
    for p in per_trial_probs:
        if p >= 1.0:
            continue
        prod *= 1.0 - (1.0 - p) ** trials
    return max(0.0, min(1.0, prod))


def independent_any_chance(per_trial_probs: list[float], trials: int = 1) -> float:
    """P(at least one of the items drops in ``trials`` trials), independent model.

    ``1 - prod_i (1 - p_i)^trials``.

    >>> round(independent_any_chance([1/500]*4), 4)
    0.008
    """
    if not per_trial_probs or trials <= 0:
        return 0.0
    prod = 1.0
    for p in per_trial_probs:
        prod *= (1.0 - p) ** trials
    return max(0.0, min(1.0, 1.0 - prod))


def independent_expected_trials(per_trial_probs: list[float]) -> float:
    """Expected trials to collect ALL items, independent model.

    Exact numeric sum of the survival function ``E[T] = sum_t P(T > t)``
    where ``P(T > t) = 1 - prod_i (1 - (1-p_i)^t)``.

    >>> round(independent_expected_trials([1/500]*4))
    1041
    """
    probs = [p for p in per_trial_probs if p > 0]
    if not probs:
        return float("inf")
    if all(p >= 1.0 for p in probs):
        return 1.0
    total = 0.0
    t = 0
    while t <= 10_000_000:
        tail = 1.0 - independent_completion_chance(probs, t)
        total += tail
        if tail < 1e-12 and t > 0:
            break
        t += 1
    return total


def independent_trials_quantile(per_trial_probs: list[float], q: float = 0.5) -> int | float:
    """Trials for q-probability (0-1) of collecting all items, independent model.

    >>> independent_trials_quantile([1/500]*4, 0.5)
    919
    """
    probs = [p for p in per_trial_probs if p > 0]
    if not probs:
        return math.inf
    expected = independent_expected_trials(probs)
    lo = max(1, int(expected * 0.1))
    hi = max(10, int(expected * 5))
    while independent_completion_chance(probs, lo) >= q and lo > 1:
        lo = max(1, lo // 2)
    while independent_completion_chance(probs, hi) < q:
        hi = int(hi * 1.5)
        if hi > 10**8:
            return math.inf
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if independent_completion_chance(probs, mid) >= q:
            hi = mid
        else:
            lo = mid
    return hi


# ═══════════════════════════════════════════════════════════════════
# "Get K of a specific item" (negative binomial)
# ═══════════════════════════════════════════════════════════════════


def expected_trials_for_item(target_count: int, per_kill_prob: float) -> float:
    """Expected kills to obtain ``target_count`` of one specific item.

    ``target_count / per_kill_prob`` — identical math to
    :func:`osrs_math.negative_binomial_mean`, named for the item-grind
    context.

    >>> expected_trials_for_item(2, 1/750)
    1500.0
    """
    if per_kill_prob <= 0:
        return float("inf")
    return target_count / per_kill_prob


def chance_of_count(
    target_count: int,
    kills: int,
    per_kill_prob: float,
    at_least: bool = True,
) -> float:
    """P(getting exactly ``target_count``, or >= if ``at_least``) in ``kills`` kills.

    >>> round(chance_of_count(2, 1500, 1/750, at_least=True), 3)
    0.594
    """
    if per_kill_prob <= 0:
        return 0.0
    if at_least:
        # P(>= target) = 1 - P(<= target-1) = binomial_sf(target-1, kills, p)
        return _p.binomial_sf(target_count - 1, kills, per_kill_prob)
    return _p.binomial_pmf(target_count, kills, per_kill_prob)


def kills_for_count_confidence(
    target_count: int,
    per_kill_prob: float,
    confidence: float = 0.5,
) -> int | float:
    """Kills for P(>= target_count) >= confidence.

    >>> kills_for_count_confidence(2, 1/750, 0.5)
    1259
    """
    if per_kill_prob <= 0:
        return math.inf
    if target_count <= 1:
        return _p.trials_for_probability(per_kill_prob, confidence)
    # Negative binomial: kills for the target_count-th success.
    return _p.negative_binomial_quantile(target_count, per_kill_prob, confidence)


# ═══════════════════════════════════════════════════════════════════
# Duplicate protection (Moons model) — EXACT closed forms
# ═══════════════════════════════════════════════════════════════════
#
# With duplicate protection, each trial yields a unique you don't own with
# probability ``rate``, regardless of how many you already own. The waiting
# times between consecutive uniques are therefore iid Geometric(rate), and
# the completion time is exactly NegativeBinomial(num_items, rate). No
# simulation required — these functions are exact and deterministic.


def with_dup_protection_expected(num_items: int, rate: float) -> float:
    """Expected trials to collect all N uniques with duplicate protection.

    Exact: ``num_items / rate``. Lower than
    :func:`coupon_collector_expected` (no wasted duplicates).

    >>> with_dup_protection_expected(12, 1/56)
    672.0
    """
    if num_items <= 0 or rate <= 0:
        return float("inf")
    return _p.negative_binomial_mean(num_items, rate)


def with_dup_protection_completion_chance(num_items: int, rate: float, trials: int) -> float:
    """P(all ``num_items`` collected after ``trials`` trials, with duplicate
    protection (the unique received is always one you don't own; once you
    own all, no more uniques drop).

    Exact: ``P(Binomial(trials, rate) >= num_items)``.

    >>> round(with_dup_protection_completion_chance(12, 1/56, 672), 3)
    0.539
    """
    if num_items <= 0:
        return 1.0
    if rate <= 0 or trials <= 0:
        return 0.0
    return _p.negative_binomial_cdf(trials, num_items, rate)


def with_dup_protection_quantile(num_items: int, rate: float, q: float = 0.5) -> int | float:
    """Trials for q-probability of completion with duplicate protection.

    Exact negative-binomial quantile.

    >>> with_dup_protection_quantile(12, 1/56, 0.95)
    1017
    """
    if num_items <= 0 or rate <= 0:
        return math.inf
    return _p.negative_binomial_quantile(num_items, rate, q)


# ═══════════════════════════════════════════════════════════════════
# Comparing protection models
# ═══════════════════════════════════════════════════════════════════


def compare_protection_models(num_items: int, rate: float) -> dict:
    """Compare expected kills for set completion with vs without dup protection.

    Both sides are exact closed forms (uniform coupon collector vs negative
    binomial), so the result is deterministic.

    >>> d = compare_protection_models(12, 1/56)
    >>> d['savings'] > 0
    True
    """
    no_prot = coupon_collector_expected(num_items, rate)
    with_prot = with_dup_protection_expected(num_items, rate)
    savings = no_prot - with_prot
    savings_pct = (savings / no_prot * 100) if no_prot > 0 else 0.0
    return {
        "no_protection": no_prot,
        "with_protection": with_prot,
        "savings": int(savings),
        "savings_pct": round(savings_pct, 1),
        "summary": (
            f"No protection: {no_prot:,.0f} kills | "
            f"With protection: {with_prot:,.0f} kills | "
            f"Saves {int(savings):,} ({savings_pct:.1f}%)"
        ),
    }


# ═══════════════════════════════════════════════════════════════════
# Set-vs-Item questions ("body OR legs")
# ═══════════════════════════════════════════════════════════════════


def expected_kills_for_any(item_rates: list[float]) -> float:
    """Expected kills to get ANY one of the listed items. ``1 / sum(rates)``.

    Mutex model: rates are per-item per-trial and at most one item drops per
    trial. For independent per-kill probabilities use
    :func:`independent_any_chance` instead.
    """
    total = sum(item_rates)
    if total <= 0:
        return float("inf")
    return 1.0 / total


def expected_kills_for_all(item_rates: list[float]) -> float:
    """Alias for :func:`coupon_collector_weighted_expected` (mutex model).

    For "full set" grinds. If your inputs are per-kill probabilities from a
    drop table (items can drop together), prefer
    :func:`osrs_math.uniques_expected_kills` (independent model).
    """
    return coupon_collector_weighted_expected(item_rates)


def expected_kills_for_subset(
    item_rates: list[float], target_indices: list[int]
) -> float:
    """Expected kills to collect a specific subset (e.g. body + legs but not helms).

    Uses coupon collector over the target items, treating others as 'misses'.
    """
    target_rates = [item_rates[i] for i in target_indices if 0 <= i < len(item_rates)]
    return coupon_collector_weighted_expected(target_rates)
