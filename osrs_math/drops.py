"""Drop rate math on :func:`osrswiki.drops` output.

Operates generically on the structured fields produced by ``osrswiki.drops()``:
``name``, ``quantity``, ``rarity``, ``rarity_fraction``, ``rolls``,
``per_roll_fraction``, ``quantity_min``, ``quantity_max``, ``price``,
``high_alch``. Pure math over that data — no item is hardcoded.

All functions degrade gracefully: missing fields → ``0``/``None``. The one
exception is :func:`per_kill_probabilities` with explicit ``item_names`` —
an unmatched name raises ``ValueError``, because silently dropping a
misspelled unique would produce a confidently wrong completion estimate.
"""

from __future__ import annotations

import math
import re
import warnings
from typing import Any

from . import probability as _p

try:
    import numpy as _np
    _HAVE_NUMPY = True
except Exception:  # pragma: no cover
    _HAVE_NUMPY = False


# ═══════════════════════════════════════════════════════════════════
# Parsing helpers
# ═══════════════════════════════════════════════════════════════════

# Comma-safe: thousands separators appear in rates like "2 × 1/1,024".
_MULTI_ROLL_RE = re.compile(r"(\d+)\s*[×x]\s*(\d[\d,]*)\s*/\s*(\d[\d,]*)")
_PLAIN_FRACTION_RE = re.compile(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)")
_INT_RE = re.compile(r"\d{1,3}(?:,\d{3})*|\d+")


def parse_fraction(fraction_str: str | None) -> tuple[int, int] | None:
    """Parse ``'5/30'`` → ``(5, 30)``. Handles ``'6 × 5/30'`` → ``(5, 30)``
    and thousands separators: ``'1/1,024'`` → ``(1, 1024)``.

    Returns ``(numerator, denominator)`` or ``None`` if unparseable.
    """
    if not fraction_str:
        return None
    s = str(fraction_str).strip()
    m = _MULTI_ROLL_RE.search(s)
    if m:
        return int(m.group(2).replace(",", "")), int(m.group(3).replace(",", ""))
    m = _PLAIN_FRACTION_RE.search(s)
    if m:
        return int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
    return None


def per_roll_probability(drops_entry: dict) -> float | None:
    """Per-roll success probability as a float (0-1).

    Uses ``per_roll_fraction`` if present, falls back to ``rarity_fraction``.
    Handles ``'N × M/D'`` notation by extracting ``M/D``.

    >>> round(per_roll_probability({'per_roll_fraction': '5/30'}), 4)
    0.1667
    >>> per_roll_probability({'rarity_fraction': '1/512'})
    0.001953125
    """
    frac = drops_entry.get("per_roll_fraction") or drops_entry.get("rarity_fraction")
    parsed = parse_fraction(frac)
    if parsed is None:
        return None
    num, den = parsed
    if den == 0:
        return None
    return num / den


def rolls_per_entry(drops_entry: dict) -> int:
    """Number of rolls for this entry. Uses parsed ``rolls`` field, defaults 1."""
    r = drops_entry.get("rolls")
    if r is None:
        return 1
    try:
        return max(1, int(r))
    except (TypeError, ValueError):
        return 1


def _parse_int(s: Any) -> int | None:
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return int(s)
    m = _INT_RE.search(str(s).replace(",", ""))
    if m:
        try:
            return int(m.group(0).replace(",", ""))
        except ValueError:
            return None
    return None


def avg_quantity(drops_entry: dict) -> float:
    """Average drop quantity. ``(min + max) / 2``.

    Degrades to parsing the ``quantity`` string, then ``0``.

    >>> avg_quantity({'quantity_min': 5, 'quantity_max': 10})
    7.5
    >>> avg_quantity({'quantity': '1'})
    1.0
    """
    lo = drops_entry.get("quantity_min")
    hi = drops_entry.get("quantity_max")
    if lo is None or hi is None:
        # Fall back to the raw quantity string.
        q = drops_entry.get("quantity")
        # Try "42–54" or "5-10" or "1"
        if q:
            nums = _INT_RE.findall(str(q).replace(",", ""))
            vals = [int(n.replace(",", "")) for n in nums if n.replace(",", "").isdigit()]
            if vals:
                return (min(vals) + max(vals)) / 2
        return 0.0
    try:
        return (int(lo) + int(hi)) / 2
    except (TypeError, ValueError):
        return 0.0


def quantity_range(drops_entry: dict) -> tuple[int, int]:
    """``(min, max)`` quantity. Falls back to ``(0, 0)`` if unparseable."""
    lo = drops_entry.get("quantity_min")
    hi = drops_entry.get("quantity_max")
    if lo is None or hi is None:
        q = drops_entry.get("quantity")
        if q:
            nums = _INT_RE.findall(str(q).replace(",", ""))
            vals = [int(n.replace(",", "")) for n in nums if n.replace(",", "").isdigit()]
            if vals:
                return min(vals), max(vals)
        return (0, 0)
    try:
        return int(lo), int(hi)
    except (TypeError, ValueError):
        return (0, 0)


def _parse_price(s: Any) -> float:
    """Parse a price string/number → float. ``0`` if unparseable."""
    if s is None:
        return 0.0
    if isinstance(s, (int, float)):
        return float(s)
    # Strip commas, coins suffix, "gp", etc.
    cleaned = str(s).replace(",", "").replace("coins", "").replace("gp", "").strip()
    # Try parsing the whole cleaned string as a number first.
    try:
        return float(cleaned)
    except ValueError:
        pass
    # Fall back to extracting the first integer-looking run.
    nums = _INT_RE.findall(cleaned)
    if nums:
        try:
            return float(nums[0].replace(",", ""))
        except ValueError:
            return 0.0
    return 0.0


def _resolve_price(entry: dict, price_field: str) -> float:
    """Resolve a price, preferring ``price_field`` and falling back to
    ``high_alch`` when the primary field is absent or zero.

    GE ``price`` is a useful value proxy even for ironmen (a Bandos
    chestplate's 22m GE price reflects its rarity/utility far better than its
    ~170k alch value), so it's preferred when present. But the bucket-backed
    ``osrswiki.drops()`` path carries ``high_alch`` on every row and no GE
    price — without this fallback, ``expected_gp`` would silently return 0.
    """
    price = _parse_price(entry.get(price_field))
    if price <= 0 and price_field != "high_alch":
        price = _parse_price(entry.get("high_alch"))
    return price


# ═══════════════════════════════════════════════════════════════════
# Expected-value math
# ═══════════════════════════════════════════════════════════════════


def probability_at_least_one(per_roll_prob: float, rolls: int, kills: int = 1) -> float:
    """P(at least one drop). ``1 - (1-p)^(rolls * kills)``.

    .. deprecated::
        Equivalent to ``at_least_one(rolls * kills, per_roll_prob)`` — prefer
        the core :func:`osrs_math.at_least_one`. Note the argument order
        differs: this function takes ``(prob, rolls, kills)``.
    """
    warnings.warn(
        "probability_at_least_one is deprecated; use at_least_one(rolls * kills, p)",
        DeprecationWarning,
        stacklevel=2,
    )
    return _p.at_least_one(rolls * kills, per_roll_prob)


def expected_per_kill(
    drops_entries: list[dict], rolls_per_kill: int | None = None
) -> list[dict]:
    """Expected quantity of each item per single kill.

    For each entry: ``rolls_per_kill * per_roll_prob * avg_qty``.
    If ``rolls_per_kill`` is ``None``, uses each entry's own ``rolls`` field.

    Returns ``[{name, expected_qty, p_at_least_one}]``.
    """
    out = []
    for e in drops_entries:
        prob = per_roll_probability(e)
        if prob is None:
            continue
        rolls = rolls_per_kill if rolls_per_kill is not None else rolls_per_entry(e)
        qty = avg_quantity(e)
        out.append({
            "name": e.get("name", "?"),
            "expected_qty": rolls * prob * qty,
            "p_at_least_one": _p.at_least_one(rolls, prob),
        })
    return out


def expected_over_kills(
    drops_entries: list[dict],
    kills: int,
    rolls_per_kill: int | None = None,
) -> list[dict]:
    """Expected total quantity of each item over ``kills`` kills.

    Returns ``[{name, expected_qty, p_at_least_one, expected_range}]`` where
    ``expected_range`` is the (5th, 95th) percentile of total quantity.
    """
    out = []
    for e in drops_entries:
        prob = per_roll_probability(e)
        if prob is None:
            continue
        rolls = rolls_per_kill if rolls_per_kill is not None else rolls_per_entry(e)
        qty = avg_quantity(e)
        total_rolls = rolls * kills
        p_any = _p.at_least_one(total_rolls, prob)
        expected_qty = total_rolls * prob * qty
        # Honest 5th-95th percentile band of the drop *count* (Binomial over
        # total_rolls), scaled by average quantity per drop. Replaces a former
        # meaningless "3x mean" heuristic.
        p5 = _p.binomial_quantile(total_rolls, prob, 0.05) if total_rolls > 0 else 0
        p95 = _p.binomial_quantile(total_rolls, prob, 0.95) if total_rolls > 0 else 0
        out.append({
            "name": e.get("name", "?"),
            "expected_qty": expected_qty,
            "p_at_least_one": p_any,
            "expected_range": (p5 * qty, p95 * qty),
        })
    return out


def expected_kills_for_item(
    drops_entries: list[dict],
    item_name: str,
    rolls_per_kill: int | None = None,
    target_count: int = 1,
) -> float:
    """Expected kills to obtain ``target_count`` of an item.

    Looks up the item's per-roll probability in entries, then:
    ``target_count / (rolls_per_kill * per_roll_prob * avg_qty)``.
    ``rolls_per_kill=None`` (default) uses each entry's own ``rolls``
    field, so multi-roll bosses (Zulrah, Grotesque Guardians) give
    correct kill counts automatically.
    """
    entry = _find_item(drops_entries, item_name)
    if entry is None:
        return float("inf")
    prob = per_roll_probability(entry)
    if prob is None or prob <= 0:
        return float("inf")
    qty = max(1.0, avg_quantity(entry))
    rolls = rolls_per_kill if rolls_per_kill is not None else rolls_per_entry(entry)
    return target_count / (rolls * prob * qty)


def kills_for_confidence(
    drops_entries: list[dict],
    item_name: str,
    confidence: float = 0.5,
    rolls_per_kill: int | None = None,
) -> int | float:
    """Kills for P(>=1) >= confidence. Default 0.5 = median.

    ``rolls_per_kill=None`` (default) uses each entry's own ``rolls`` field.
    """
    entry = _find_item(drops_entries, item_name)
    if entry is None:
        return math.inf
    prob = per_roll_probability(entry)
    if prob is None or prob <= 0:
        return math.inf
    rolls = rolls_per_kill if rolls_per_kill is not None else rolls_per_entry(entry)
    if confidence >= 1.0:
        return math.inf
    # per-kill prob = 1-(1-p)^rolls; solve for kills: log(1-conf)/log(1-p_kill)
    per_kill = 1.0 - (1.0 - prob) ** rolls
    if per_kill >= 1.0:
        return 1
    kills = math.log(1.0 - confidence) / math.log(1.0 - per_kill)
    return max(1, math.ceil(kills))


def expected_gp(
    drops_entries: list[dict],
    kills: int,
    rolls_per_kill: int | None = None,
    price_field: str = "price",
) -> dict:
    """Expected GP value over N kills.

    Uses a price field from drops entries (``'price'`` = GE, ``'high_alch'``
    = alch value). GE ``price`` is preferred as a value proxy even for
    ironmen; when it's absent (the bucket-backed ``osrswiki.drops()`` path),
    the value falls back to ``high_alch`` rather than silently being 0. See
    :func:`_resolve_price`.

    Returns ``{'total_gp', 'per_kill', 'by_item'}``.

    Items without parseable prices contribute 0 (degraded).
    """
    per_kill = expected_per_kill(drops_entries, rolls_per_kill=rolls_per_kill)
    price_map = {e.get("name", "?"): e for e in drops_entries}
    by_item = {}
    total = 0.0
    for row in per_kill:
        name = row["name"]
        entry = price_map.get(name, {})
        price = _resolve_price(entry, price_field)
        gp = row["expected_qty"] * price
        if gp > 0:
            by_item[name] = gp
            total += gp
    return {
        "total_gp": total * kills,
        "per_kill": total,
        "by_item": {k: v * kills for k, v in by_item.items()},
    }


def drop_summary(
    drops_entries: list[dict],
    kills: int = 1,
    rolls_per_kill: int | None = None,
    price_field: str = "price",
) -> str:
    """Human-readable table: name, per-kill chance, expected qty over N, value.

    Appends a total expected-GP line. ``price_field`` defaults to GE ``price``
    with ``high_alch`` fallback (see :func:`_resolve_price`).
    """
    rows = expected_over_kills(drops_entries, kills=kills, rolls_per_kill=rolls_per_kill)
    price_map = {e.get("name", "?"): e for e in drops_entries}
    lines = [f"{'Item':<30} {'P(≥1)':>8} {'E[qty]':>10} {'E[gp]':>12}"]
    lines.append("-" * 64)
    grand_total = 0.0
    for r in sorted(rows, key=lambda x: x["p_at_least_one"], reverse=True):
        name = r["name"]
        price = _resolve_price(price_map.get(name, {}), price_field)
        gp = r["expected_qty"] * price
        grand_total += gp
        lines.append(
            f"{name:<30.30} {r['p_at_least_one']:>7.1%} {r['expected_qty']:>10.2f} {gp:>12,.0f}"
        )
    lines.append("-" * 64)
    lines.append(f"{'Total expected GP':<30} {'':>8} {'':>10} {grand_total:>12,.0f}")
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════
# Uniques / set completion bridge (drops → collection math)
# ═══════════════════════════════════════════════════════════════════


def per_kill_probabilities(
    drops_entries: list[dict], item_names: list[str] | None = None
) -> dict[str, float]:
    """Per-kill drop probability for each item: ``{name: p}``.

    ``p_kill = 1 - (1 - p_roll) ** rolls`` using each entry's own ``rolls``
    field (multi-roll bosses handled). If ``item_names`` is given, only
    those items are returned (each fuzzy-matched against the table, same
    rules as :func:`expected_kills_for_item`); a name that matches nothing
    raises ``ValueError`` — silently dropping a misspelled unique would
    produce a confidently wrong completion estimate.

    These probabilities are the inputs to the ``independent_*`` collection
    functions (items drop independently per kill — a kill can yield several
    uniques or none).

    >>> per_kill_probabilities([{'name': 'Whip', 'rarity_fraction': '1/512'}])
    {'Whip': 0.001953125}
    """
    if item_names is None:
        out: dict[str, float] = {}
        for e in drops_entries:
            prob = per_roll_probability(e)
            if prob is None or prob <= 0:
                continue
            name = e.get("name", "?")
            p_kill = _p.at_least_one(rolls_per_entry(e), prob)
            # Same-named entries (multiple sources/versions) merge as
            # independent chances: P(any) = 1 - (1-p1)(1-p2).
            out[name] = 1.0 - (1.0 - out.get(name, 0.0)) * (1.0 - p_kill)
        return out
    out = {}
    unmatched = []
    for name in item_names:
        entry = _find_item(drops_entries, name)
        if entry is None:
            unmatched.append(name)
            continue
        prob = per_roll_probability(entry)
        if prob is None or prob <= 0:
            unmatched.append(f"{name} (no parseable rate)")
            continue
        out[entry.get("name", name)] = _p.at_least_one(rolls_per_entry(entry), prob)
    if unmatched:
        raise ValueError(f"No drop-table match for: {', '.join(unmatched)}")
    return out


def any_drop_probability(
    drops_entries: list[dict],
    kills: int = 1,
    item_names: list[str] | None = None,
) -> float:
    """P(at least one of the listed items drops in ``kills`` kills).

    Items are independent: ``1 - prod_i (1 - p_i) ** kills`` where ``p_i``
    is each item's per-kill probability (see :func:`per_kill_probabilities`).
    With ``item_names=None``, covers every parseable entry in the table
    ("chance of ANY drop").

    >>> round(any_drop_probability([{'name': 'Whip', 'rarity_fraction': '1/512'}], kills=100), 3)
    0.178
    """
    from . import collection as _c
    probs = list(per_kill_probabilities(drops_entries, item_names).values())
    return _c.independent_any_chance(probs, trials=kills)


def uniques_expected_kills(
    drops_entries: list[dict], item_names: list[str] | None = None
) -> float:
    """Expected kills to collect ALL of the listed uniques (independent model).

    The bridge from a drop table to set completion: extracts per-kill
    probabilities (accounting for each entry's ``rolls``), then computes the
    exact expected completion time under the independent model — a kill can
    drop several uniques or none.

    >>> round(uniques_expected_kills([{'name': f'U{i}', 'rarity_fraction': '1/500'} for i in range(4)]))
    1041
    """
    from . import collection as _c
    probs = list(per_kill_probabilities(drops_entries, item_names).values())
    return _c.independent_expected_trials(probs)


def uniques_completion_chance(
    drops_entries: list[dict],
    kills: int,
    item_names: list[str] | None = None,
) -> float:
    """P(all listed uniques collected after ``kills`` kills), independent model.

    >>> round(uniques_completion_chance([{'name': f'U{i}', 'rarity_fraction': '1/500'} for i in range(4)], 1000), 3)
    0.56
    """
    from . import collection as _c
    probs = list(per_kill_probabilities(drops_entries, item_names).values())
    return _c.independent_completion_chance(probs, kills)


def uniques_kills_for_confidence(
    drops_entries: list[dict],
    confidence: float = 0.5,
    item_names: list[str] | None = None,
) -> int | float:
    """Kills for q-probability of collecting all listed uniques (median default).

    >>> uniques_kills_for_confidence([{'name': f'U{i}', 'rarity_fraction': '1/500'} for i in range(4)], 0.5)
    919
    """
    from . import collection as _c
    probs = list(per_kill_probabilities(drops_entries, item_names).values())
    return _c.independent_trials_quantile(probs, confidence)


# ═══════════════════════════════════════════════════════════════════
# Loot simulation (structured)
# ═══════════════════════════════════════════════════════════════════


def _build_loot_table(
    drops_entries: list[dict], rolls_per_kill: int | None
) -> list[tuple[str, float, int, int, int]]:
    """(name, prob, qty_lo, qty_hi, rolls) per parseable entry."""
    table = []
    for e in drops_entries:
        prob = per_roll_probability(e)
        if prob is None or prob <= 0:
            continue
        lo, hi = quantity_range(e)
        rolls = rolls_per_kill if rolls_per_kill is not None else rolls_per_entry(e)
        table.append((e.get("name", "?"), prob, lo, hi, rolls))
    return table


def _simulate_quantity_samples(
    table: list[tuple[str, float, int, int, int]],
    kills: int,
    iterations: int,
    seed: int | None,
) -> dict[str, list[float]]:
    """Shared loot sampler: ``{item_name: [total qty per iteration]}``.

    Each entry is rolled independently; each drop's quantity is uniform on
    [lo, hi]. Same-named entries merge into one total (independent rolls).
    Vectorized with numpy when available (counts ~ Binomial(kills*rolls, p)
    per item, drawn for all iterations at once); pure-Python fallback
    otherwise. Both paths honor ``seed`` and never disturb the caller's RNG
    state.

    Used by :func:`simulate_kills` (per-item distributions) and
    ``banking.banked_xp_simulated`` (dot with XP-per-unit) so both share one
    sampling implementation.
    """
    names = []
    for name, *_ in table:
        if name not in names:
            names.append(name)
    if _HAVE_NUMPY:
        rng = _np.random.default_rng(seed)
        totals = {name: _np.zeros(iterations, dtype=float) for name in names}
        for name, prob, lo, hi, rolls in table:
            counts = rng.binomial(kills * rolls, prob, size=iterations)
            if hi > lo:
                total_draws = int(counts.sum())
                draws = rng.integers(lo, hi + 1, size=total_draws)
                cum = _np.concatenate(([0], _np.cumsum(draws)))
                ends = _np.cumsum(counts)
                starts = ends - counts
                qty_totals = cum[ends] - cum[starts]
            else:
                qty_totals = counts * lo
            totals[name] += qty_totals
        return {name: arr.tolist() for name, arr in totals.items()}
    # Pure-Python fallback.
    import random
    with _p._seeded(seed):
        totals = {name: [0.0] * iterations for name in names}
        for it in range(iterations):
            for name, prob, lo, hi, rolls in table:
                total_rolls = kills * rolls
                got = 0
                for _ in range(total_rolls):
                    if random.random() < prob:
                        got += random.randint(lo, hi) if hi > lo else lo
                totals[name][it] += got
        return totals


def simulate_kills(
    drops_entries: list[dict],
    kills: int,
    rolls_per_kill: int | None = None,
    iterations: int = 10000,
    seed: int | None = None,
) -> dict:
    """Monte Carlo: simulate ``kills`` kills ``iterations`` times.

    Each item is rolled **independently** per roll — OSRS drop tables are not
    mutually exclusive, so a kill can drop several items or none. When
    ``rolls_per_kill`` is ``None`` (default), each entry's own ``rolls`` field
    is used, so multi-roll bosses (Zulrah, Grotesque Guardians, Moons) are
    handled correctly — matching :func:`expected_over_kills` and
    :func:`banked_xp_simulated`.

    Each dropped quantity is sampled uniformly from ``[min, max]``. Returns
    ``{item_name: SimulationResult}`` for each item in the table.

    Use this when quantity variance matters or you need P(total > X). For
    simple expected values, use :func:`expected_over_kills` (closed-form).
    """
    table = _build_loot_table(drops_entries, rolls_per_kill)
    samples = _simulate_quantity_samples(table, kills, iterations, seed)
    return {name: _p._aggregate(vals) for name, vals in samples.items()}


# ═══════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════


def _find_item(drops_entries: list[dict], item_name: str) -> dict | None:
    """Case-insensitive item lookup in drops entries.

    Tries an exact (case-insensitive) match first, then falls back to the
    first substring match. Note the substring fallback is order-dependent:
    a query like ``"sword"`` returns whichever sword-shaped item appears
    first in the table, not all of them.
    """
    target = item_name.lower().strip()
    for e in drops_entries:
        if e.get("name", "").lower() == target:
            return e
    # Substring fallback.
    for e in drops_entries:
        if target in e.get("name", "").lower():
            return e
    return None
