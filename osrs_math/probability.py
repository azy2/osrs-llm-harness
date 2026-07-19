"""Statistical primitives and the Monte Carlo simulation harness.

Pure stats functions reused by every other module. No game logic. Uses
``scipy.stats`` when available for speed/accuracy on the heavy distribution
functions (binomial / negative-binomial / hypergeometric CDFs), falling back
to pure-:mod:`math` implementations otherwise. The simulation harness uses
``numpy`` when available for fast percentile computation but works without it.
"""

from __future__ import annotations

import math
import random
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable


@contextmanager
def _seeded(seed: int | None):
    """Seed the global :mod:`random` module for the block, then RESTORE the
    caller's RNG state. Seeding without restore would leak side effects into
    any caller that uses ``random`` after the simulation returns."""
    if seed is None:
        yield
        return
    state = random.getstate()
    try:
        random.seed(seed)
        yield
    finally:
        random.setstate(state)

# ── Optional numeric backends ────────────────────────────────────────
try:
    from scipy.stats import binom as _binom, nbinom as _nbinom, hypergeom as _hypergeom
    _HAVE_SCIPY = True
except Exception:  # pragma: no cover
    _HAVE_SCIPY = False

try:
    import numpy as _np
    _HAVE_NUMPY = True
except Exception:  # pragma: no cover
    _HAVE_NUMPY = False


# ═══════════════════════════════════════════════════════════════════
# Discrete probability
# ═══════════════════════════════════════════════════════════════════


def binomial_pmf(k: int, n: int, p: float) -> float:
    """P(exactly k successes in n trials at prob p)."""
    if p <= 0.0:
        return 1.0 if k == 0 else 0.0
    if p >= 1.0:
        return 1.0 if k == n else 0.0
    if k < 0 or k > n:
        return 0.0
    return math.comb(n, k) * (p ** k) * ((1.0 - p) ** (n - k))


def binomial_cdf(k: int, n: int, p: float) -> float:
    """P(at most k successes in n trials)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if _HAVE_SCIPY:
        return float(_binom.cdf(k, n, p))
    return sum(binomial_pmf(i, n, p) for i in range(k + 1))


def binomial_sf(k: int, n: int, p: float) -> float:
    """P(at least k+1 successes) = 1 - cdf(k). Survival function.

    ``binomial_sf(0, N, p)`` = "chance of >=1 drop in N kills".
    """
    if k < 0:
        return 1.0
    if k >= n:
        return 0.0
    if _HAVE_SCIPY:
        return float(_binom.sf(k, n, p))
    return 1.0 - binomial_cdf(k, n, p)


def binomial_quantile(n: int, p: float, q: float) -> int:
    """Smallest ``k`` with ``P(X <= k) >= q`` for ``X ~ Binomial(n, p)``.

    The q-th percentile (0-1) of drop counts over ``n`` independent trials.
    Use for honest "expected range" bands instead of an arbitrary multiple of
    the mean.

    >>> binomial_quantile(1000, 1/512, 0.5)
    2
    >>> binomial_quantile(1000, 1/512, 0.95)
    4
    """
    if n <= 0 or p <= 0.0:
        return 0
    if p >= 1.0:
        return n
    if q <= 0.0:
        return 0
    if q >= 1.0:
        return n
    if _HAVE_SCIPY:
        return int(_binom.ppf(q, n, p))
    # Walk the PMF upward; early-exit once the CDF crosses q. Efficient even
    # for large n because the walk stops near the requested quantile.
    cdf = 0.0
    for k in range(0, n + 1):
        cdf += binomial_pmf(k, n, p)
        if cdf >= q:
            return k
    return n


def at_least_one(n: int, p: float) -> float:
    """P(at least 1 success in n trials). ``1 - (1-p)^n``.

    >>> round(at_least_one(1000, 1/512), 3)
    0.858
    """
    if n <= 0 or p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    return 1.0 - (1.0 - p) ** n


def expected_trials(p: float) -> float:
    """Expected trials for first success (geometric mean). ``1/p``."""
    if p <= 0.0:
        return float("inf")
    return 1.0 / p


def trials_for_probability(p: float, target_prob: float = 0.5) -> int | float:
    """Trials for P(>=1 success) >= target_prob.

    Returns ``math.inf`` for impossible targets (p<=0 with target>0, or
    target_prob >= 1).

    >>> trials_for_probability(1/512, 0.5)
    355
    """
    if p <= 0.0:
        return math.inf if target_prob > 0 else 0
    if p >= 1.0:
        return 1
    if target_prob <= 0.0:
        return 0
    if target_prob >= 1.0:
        return math.inf
    n = math.log(1.0 - target_prob) / math.log(1.0 - p)
    return max(1, math.ceil(n))


def trials_for_confidence(p: float, confidence: float = 0.95) -> int | float:
    """Trials for P(>=1) >= confidence. Default 95%.

    >>> trials_for_confidence(1/512, 0.95)
    1533
    """
    return trials_for_probability(p, confidence)


def geometric_cdf(k: int, p: float) -> float:
    """P(success within k trials) = 1 - (1-p)^k."""
    if k <= 0 or p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    return 1.0 - (1.0 - p) ** k


def negative_binomial_mean(r: int, p: float) -> float:
    """Expected trials for r successes. ``r / p``.

    Also known as "expected kills for K of an item" — see
    :func:`osrs_math.expected_trials_for_item`.
    """
    if p <= 0.0:
        return float("inf")
    return r / p


def negative_binomial_cdf(k: int, r: int, p: float) -> float:
    """P(r-th success occurs on or before trial k).

    Sum of P(exactly j successes in k trials) for j >= r, which equals
    ``binomial_sf(r-1, k, p)``.
    """
    if k < r:
        return 0.0
    return binomial_sf(r - 1, k, p)


def negative_binomial_quantile(r: int, p: float, q: float) -> int:
    """Smallest ``k`` with ``P(r-th success by trial k) >= q``.

    The q-th percentile (0-1) of trials needed for ``r`` successes — e.g.
    the 95th-percentile kill count for collecting all uniques under
    duplicate protection (a NegativeBinomial waiting time).

    >>> negative_binomial_quantile(12, 1/56, 0.95)
    1017
    >>> negative_binomial_quantile(2, 1/750, 0.5)
    1259
    """
    if r <= 0:
        return 0
    if p <= 0.0:
        return math.inf  # type: ignore[return-value]
    if p >= 1.0:
        return r
    if q <= 0.0:
        return r
    if q >= 1.0:
        return math.inf  # type: ignore[return-value]
    if _HAVE_SCIPY:
        # scipy's nbinom counts FAILURES before the r-th success; the
        # trials parametrization adds r back.
        return int(_nbinom.ppf(q, r, p)) + r
    # Binary search on the monotone CDF.
    lo, hi = r, max(2 * r, int(negative_binomial_mean(r, p) * 2))
    while negative_binomial_cdf(hi, r, p) < q:
        hi *= 2
        if hi > 10**9:
            return math.inf  # type: ignore[return-value]
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if negative_binomial_cdf(mid, r, p) >= q:
            hi = mid
        else:
            lo = mid
    return hi


def hypergeometric_pmf(k: int, n: int, K: int, N: int) -> float:
    """P(exactly k successes) drawing n from population N containing K successes.

    Used for clue scroll reward draws and batch loot without replacement.
    """
    if n < 0 or K < 0 or N <= 0 or n > N or K > N or k < 0:
        return 0.0
    if k > min(n, K) or (n - k) > (N - K):
        return 0.0
    if _HAVE_SCIPY:
        # scipy param order: hypergeom(M=pop, n=successes, N=draws)
        return float(_hypergeom.pmf(k, N, K, n))
    denom = math.comb(N, n)
    if denom == 0:
        return 0.0
    return (math.comb(K, k) * math.comb(N - K, n - k)) / denom


def hypergeometric_cdf(k: int, n: int, K: int, N: int) -> float:
    """P(at most k successes) drawing n from population N with K successes.

    >>> round(hypergeometric_cdf(1, 10, 5, 50), 4)
    0.7419
    """
    if k < 0:
        return 0.0
    if k >= min(n, K):
        return 1.0
    if _HAVE_SCIPY:
        return float(_hypergeom.cdf(k, N, K, n))
    return sum(hypergeometric_pmf(i, n, K, N) for i in range(k + 1))


def hypergeometric_sf(k: int, n: int, K: int, N: int) -> float:
    """P(at least k+1 successes) = 1 - cdf(k)."""
    if k < 0:
        return 1.0
    if k >= min(n, K):
        return 0.0
    if _HAVE_SCIPY:
        return float(_hypergeom.sf(k, N, K, n))
    return 1.0 - hypergeometric_cdf(k, n, K, N)


# ═══════════════════════════════════════════════════════════════════
# Quantile / "dry streak" math
# ═══════════════════════════════════════════════════════════════════


def dry_streak_prob(kills: int, p: float) -> float:
    """P(no drop in ``kills`` trials). ``(1-p)^kills``.

    >>> round(dry_streak_prob(2000, 1/512), 3)
    0.02
    """
    if kills <= 0 or p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    return (1.0 - p) ** kills


def unlucky_percentile(kills: int, p: float) -> float:
    """What percentile of players are this dry or drier? (0-100).

    Equals ``dry_streak_prob * 100``. >95th percentile = genuinely unlucky.
    """
    return dry_streak_prob(kills, p) * 100.0


def median_trials(p: float) -> int | float:
    """Median trials to first success = ``trials_for_probability(p, 0.5)``."""
    return trials_for_probability(p, 0.5)


def variance_trials(p: float) -> float:
    """Variance of the geometric distribution = ``(1-p)/p^2``."""
    if p <= 0.0:
        return float("inf")
    return (1.0 - p) / (p * p)


def stdev_trials(p: float) -> float:
    """Std dev of trials to first success. ``sqrt((1-p))/p``."""
    if p <= 0.0:
        return float("inf")
    return math.sqrt(1.0 - p) / p


# ═══════════════════════════════════════════════════════════════════
# Monte Carlo simulation harness
# ═══════════════════════════════════════════════════════════════════


@dataclass
class SimulationResult:
    """Aggregate statistics over a batch of simulation runs."""

    mean: float
    stdev: float
    min: float
    max: float
    percentile_5: float
    percentile_25: float
    percentile_50: float
    percentile_75: float
    percentile_95: float
    samples: int
    raw: list = field(default_factory=list)

    def ci(self, confidence: float = 0.95) -> tuple[float, float]:
        """Confidence interval for the mean (normal approximation)."""
        if self.samples <= 1 or self.stdev <= 0:
            return (self.mean, self.mean)
        # z for two-tailed confidence.
        if _HAVE_SCIPY:
            from scipy.stats import norm
            z = float(norm.ppf(0.5 + confidence / 2.0))
        else:
            z = {0.90: 1.645, 0.95: 1.96, 0.99: 2.576}.get(round(confidence, 2), 1.96)
        se = self.stdev / math.sqrt(self.samples)
        return (self.mean - z * se, self.mean + z * se)

    def summary(self) -> str:
        """One-line: ``mean=1234 (±std), 5th-95th: 990-1490, n=50000``."""
        return (
            f"mean={self.mean:,.2f} (±{self.stdev:,.2f}), "
            f"5th-95th: {self.percentile_5:,.0f}-{self.percentile_95:,.0f}, "
            f"n={self.samples}"
        )


def simulate(
    fn: Callable[[], float],
    iterations: int = 10000,
    seed: int | None = None,
) -> SimulationResult:
    """Run ``fn()`` ``iterations`` times, return aggregate statistics.

    The caller's ``fn`` handles game mechanics (suppression, nested tables);
    this handles the statistics. If ``seed`` is given, the global :mod:`random`
    module is seeded first so a caller that uses ``random.random()`` is
    reproducible — and the previous RNG state is restored afterwards, so the
    simulation never disturbs the caller's random stream.
    """
    with _seeded(seed):
        samples = [float(fn()) for _ in range(iterations)]
    return _aggregate(samples)


def simulate_distribution(
    fn: Callable[[], float],
    iterations: int = 10000,
    bins: int = 20,
    seed: int | None = None,
) -> dict[float, float]:
    """Like :func:`simulate` but returns a binned histogram.

    Returns ``{bin_center: proportion}`` with float bin centers.
    """
    with _seeded(seed):
        samples = [float(fn()) for _ in range(iterations)]
    if not samples:
        return {}
    if _HAVE_NUMPY:
        arr = _np.asarray(samples)
        counts, edges = _np.histogram(arr, bins=bins)
        centers = (edges[:-1] + edges[1:]) / 2.0
        total = counts.sum() or 1
        return {float(c): float(v / total) for c, v in zip(centers, counts)}
    lo, hi = min(samples), max(samples)
    if hi == lo:
        return {float(lo): 1.0}
    width = (hi - lo) / bins
    counts = [0] * bins
    for s in samples:
        idx = min(bins - 1, int((s - lo) / width))
        counts[idx] += 1
    total = sum(counts) or 1
    return {float(lo + (i + 0.5) * width): counts[i] / total for i in range(bins)}


def confidence_interval(samples: list[float], confidence: float = 0.95) -> tuple[float, float]:
    """Mean-centered CI using normal approximation. Standalone use.

    Raises ``ValueError`` on an empty sample list (a caller bug — silently
    returning ``(0, 0)`` would masquerade as a real estimate).
    """
    if not samples:
        raise ValueError("confidence_interval requires at least one sample")
    res = _aggregate([float(s) for s in samples])
    return res.ci(confidence)


def percentile(samples: list[float], q: float) -> float:
    """q-th percentile (0-100) of a sample list.

    Raises ``ValueError`` on an empty sample list (a caller bug — silently
    returning ``0.0`` would masquerade as a real percentile).
    """
    if not samples:
        raise ValueError("percentile requires at least one sample")
    s = sorted(float(x) for x in samples)
    if _HAVE_NUMPY:
        return float(_np.percentile(_np.asarray(s), q))
    if len(s) == 1:
        return s[0]
    rank = (q / 100.0) * (len(s) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return s[lo]
    frac = rank - lo
    return s[lo] * (1 - frac) + s[hi] * frac


# ── internal ─────────────────────────────────────────────────────────


def _aggregate(samples: list[float]) -> SimulationResult:
    n = len(samples)
    if n == 0:
        return SimulationResult(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, [])
    if _HAVE_NUMPY:
        arr = _np.asarray(samples, dtype=float)
        mean = float(arr.mean())
        std = float(arr.std(ddof=1)) if n > 1 else 0.0
        p = lambda q: float(_np.percentile(arr, q))
        return SimulationResult(
            mean=mean,
            stdev=std,
            min=float(arr.min()),
            max=float(arr.max()),
            percentile_5=p(5),
            percentile_25=p(25),
            percentile_50=p(50),
            percentile_75=p(75),
            percentile_95=p(95),
            samples=n,
            raw=samples,
        )
    mean = sum(samples) / n
    if n > 1:
        var = sum((x - mean) ** 2 for x in samples) / (n - 1)
        std = math.sqrt(var)
    else:
        std = 0.0
    s_sorted = sorted(samples)
    pct = lambda q: _pct_sorted(s_sorted, q)
    return SimulationResult(
        mean=mean,
        stdev=std,
        min=s_sorted[0],
        max=s_sorted[-1],
        percentile_5=pct(5),
        percentile_25=pct(25),
        percentile_50=pct(50),
        percentile_75=pct(75),
        percentile_95=pct(95),
        samples=n,
        raw=samples,
    )


def _pct_sorted(s: list[float], q: float) -> float:
    if len(s) == 1:
        return s[0]
    rank = (q / 100.0) * (len(s) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return s[lo]
    frac = rank - lo
    return s[lo] * (1 - frac) + s[hi] * frac
