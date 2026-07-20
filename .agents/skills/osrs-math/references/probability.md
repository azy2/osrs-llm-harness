# Probability and Collection Reference

## Math Tool (osrs_math)

```python
import osrs_math as m
```

The repeated mathematical patterns of OSRS. The calculation modules are pure: data comes from `osrswiki` or the caller, and the library does the math. The documented banking convenience fetchers and the separate `GIMClient` account subsystem perform I/O. Calculations use `scipy`/`numpy` when available (this project's `flake.nix` provides them via `nix develop`/direnv), with pure-`math` fallbacks otherwise.

Submodules: `probability`, `drops`, `collection`, `xp`, `ticks`, `jagex_interp`, `banking`, `groupiron`. The top-level package re-exports everything, so `m.coupon_collector_expected(...)` works directly.

### `probability` — stats primitives + simulation

```python
m.at_least_one(1000, 1/512)            # P(≥1 in 1000 kills) → 0.858
m.expected_trials(1/512)              # mean kills for 1 → 512
m.median_trials(1/512)                # median → 355
m.trials_for_confidence(1/512, 0.95)  # 95% confident → 1533
m.dry_streak_prob(2000, 1/512)        # P(going 2000 dry) → 0.020
m.unlucky_percentile(2000, 1/512)    # percentile (0-100) → 2.0

m.binomial_pmf(k, n, p) / binomial_cdf(k,n,p) / binomial_sf(k,n,p)  # survival fn = P(≥k+1)
m.binomial_quantile(n, p, q)          # smallest k with P(X≤k) ≥ q; honest drop-count percentile bands
m.negative_binomial_mean(r, p)        # r/p
m.negative_binomial_cdf(k, r, p)      # P(r-th success by trial k)
m.negative_binomial_quantile(r, p, q) # smallest k with P(r-th success by trial k) ≥ q
m.hypergeometric_pmf(k, n, K, N)      # draws without replacement (clue rewards, batch loot)
m.hypergeometric_cdf(k, n, K, N) / hypergeometric_sf(k, n, K, N)  # ≤k / ≥k+1

m.variance_trials(p) / m.stdev_trials(p)  # geometric spread — drop grinds have huge variance

# Simulation harness (for nested tables, suppression, dup protection, anything intractable)
def one_run():
    # your boss-specific mechanics here
    return metric  # kills, xp, gp — whatever you're measuring

res = m.simulate(one_run, iterations=10000, seed=42)
# res.mean, res.stdev, res.percentile_5/25/50/75/95, res.min, res.max, res.raw
# res.ci(0.95) → (lower, upper) CI for the mean
# res.summary() → "mean=1234 (±std), 5th-95th: 990-1490, n=50000"
# seed= is reproducible AND side-effect-free (caller's RNG state is restored)
m.simulate_distribution(one_run, iterations=10000, bins=20)  # binned histogram
m.percentile(samples, q)              # q-th percentile (0-100); raises on empty input
```

### `collection` — coupon collector, set completion, duplicates

**⚠️ Rate semantics — the #1 way to get a factor-of-N wrong answer.** The three models:

1. **Uniform** (`coupon_collector_*`): `any_unique_rate` = per-trial chance of getting *a* unique AT ALL (then uniform among the set). Per-item rate = `any_unique_rate / n`.
2. **Weighted** (`coupon_collector_weighted_*`): `rates[i]` = per-trial rate of item `i`, mutually exclusive per trial (requires `sum(rates) ≤ 1`, raises otherwise).
   The two agree when `any_unique_rate == n * per_item_rate`: `coupon_collector_expected(6, 6/192) == coupon_collector_weighted_expected([1/192]*6)`.
3. **Independent** (`independent_*`): each item drops independently per trial — the right model for **per-kill probabilities from a drop table** (a kill can drop several uniques). Build inputs with `m.per_kill_probabilities(drops)` or just use the `uniques_*` bridge functions directly on drop entries.

```python
# Uniform (all uniques same rate) — rate = chance of ANY unique per trial
m.coupon_collector_expected(6, 1/192)              # 6 uniques, any-unique rate 1/192 → 2822
m.coupon_collector_completion_chance(6, 1/192, 5000)  # P(complete) at N trials
m.coupon_collector_quantile(6, 1/192, 0.5)        # median trials
m.coupon_collector_distribution(6, 1/192)         # full CDF {trials: P}
m.coupon_collector_expected_duplicates(6, 1/192, at_trials=None)

# Weighted (per-item rates, mutex per trial) — inclusion-exclusion
m.coupon_collector_weighted_expected([1/192]*6)   # = coupon_collector_expected(6, 6/192)
m.coupon_collector_weighted_completion_chance(rates, trials)
m.coupon_collector_weighted_quantile(rates, q=0.5)

# Independent (per-kill probabilities from a drop table)
m.independent_completion_chance([1/500]*4, 1000) # prod(1-(1-p)^t) — exact
m.independent_any_chance([1/500]*4)              # P(≥1 of the items this trial)
m.independent_expected_trials([1/500]*4)         # → 1041 (≈ H_4/p)
m.independent_trials_quantile([1/500]*4, 0.5)    # → 919

# "Get K of one item" (negative binomial — NOT coupon collector)
m.expected_trials_for_item(2, 1/750)             # 2 Pharaoh's sceptres → 1500
m.chance_of_count(2, 1500, 1/750, at_least=True)  # P(≥2 in 1500)
m.kills_for_count_confidence(2, 1/750, 0.5)       # median kills for 2

# Duplicate protection (Moons model — EXACT NegativeBinomial, no simulation/seeds)
m.with_dup_protection_expected(12, 1/56)              # exactly 12/ (1/56) = 672
m.with_dup_protection_completion_chance(12, 1/56, trials)  # = P(Bin(trials, rate) ≥ 12)
m.with_dup_protection_quantile(12, 1/56, q=0.95)      # → 1017

# Compare (both sides exact → deterministic)
m.compare_protection_models(12, 1/56)
# → {'no_protection', 'with_protection', 'savings', 'savings_pct', 'summary'}

# Set-vs-item ("body OR legs")
m.expected_kills_for_any(item_rates)        # 1 / sum(rates) — mutex model
m.expected_kills_for_all(item_rates)         # = weighted coupon collector
m.expected_kills_for_subset(item_rates, target_indices)
```

**Don't conflate** "get K of one item" (negative binomial) with "collect a set" (coupon collector) — they're different problems with different functions.

## Reproducibility

Only true Monte Carlo functions need a seed: `simulate`,
`simulate_distribution`, `simulate_kills`, and `banked_xp_simulated` accept
`seed=` and restore the caller's RNG state. Duplicate-protection functions such
as `with_dup_protection_*` and `compare_protection_models` use exact
negative-binomial formulas and are deterministic; do not invent a seed
parameter for them.
