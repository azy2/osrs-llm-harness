# Probability and collection reference

`osrs_math` re-exports the `probability`, `drops`, `collection`, `xp`, `ticks`,
`jagex_interp`, `banking`, and `groupiron` modules:

```python
import osrs_math as m
```

Calculation modules are pure except for documented Wiki-backed banking helpers
and the separate `GIMClient` account subsystem. NumPy and SciPy are used when
available, with pure-`math` fallbacks.

## Probability primitives

```python
m.at_least_one(1000, 1 / 512)
m.expected_trials(1 / 512)
m.median_trials(1 / 512)
m.trials_for_confidence(1 / 512, 0.95)
m.dry_streak_prob(2000, 1 / 512)
m.unlucky_percentile(2000, 1 / 512)

m.binomial_pmf(k, n, p)
m.binomial_cdf(k, n, p)
m.binomial_sf(k, n, p)                  # P(X >= k + 1)
m.binomial_quantile(n, p, q)

m.negative_binomial_mean(r, p)
m.negative_binomial_cdf(k, r, p)
m.negative_binomial_quantile(r, p, q)

m.hypergeometric_pmf(k, n, K, N)
m.hypergeometric_cdf(k, n, K, N)
m.hypergeometric_sf(k, n, K, N)

m.variance_trials(p)
m.stdev_trials(p)
```

Use the hypergeometric functions for draws without replacement.

## Simulation

Use simulation for nested tables, suppression, custom duplicate protection, or
another mechanic without a tractable exact model.

```python
def one_run():
    return metric

res = m.simulate(one_run, iterations=10_000, seed=42)
res.ci(0.95)
res.summary()

m.simulate_distribution(one_run, iterations=10_000, bins=20)
m.percentile(samples, q)
```

`SimulationResult` exposes mean, standard deviation, 5th/25th/50th/75th/95th
percentiles, minimum, maximum, and raw samples. A seed makes the result
reproducible without changing the caller's random state.

## Choose the collection model

The rate meaning differs across three families:

| Model | Input rate | Use when |
|---|---|---|
| Uniform `coupon_collector_*` | Chance of any unique per trial; each unique is equally likely. | One mutually exclusive unique table with equal weights. |
| Weighted `coupon_collector_weighted_*` | Per-item rates whose sum is at most one. | One mutually exclusive unique table with unequal weights. |
| Independent `independent_*` | Each item's probability per trial. | One kill can award several target items independently. |

For six equally weighted items at `1/192` each, the uniform any-unique rate is
`6/192`. Passing `1/192` as the uniform rate creates a factor-of-six error.

```python
# Uniform.
m.coupon_collector_expected(6, 6 / 192)
m.coupon_collector_completion_chance(6, 6 / 192, 5000)
m.coupon_collector_quantile(6, 6 / 192, 0.5)
m.coupon_collector_distribution(6, 6 / 192)
m.coupon_collector_expected_duplicates(6, 6 / 192, at_trials=None)

# Weighted and mutually exclusive.
rates = [1 / 192] * 6
m.coupon_collector_weighted_expected(rates)
m.coupon_collector_weighted_completion_chance(rates, trials)
m.coupon_collector_weighted_quantile(rates, q=0.5)

# Independent per trial.
rates = [1 / 500] * 4
m.independent_completion_chance(rates, 1000)
m.independent_any_chance(rates)
m.independent_expected_trials(rates)
m.independent_trials_quantile(rates, 0.5)
```

Build independent per-kill inputs with `m.per_kill_probabilities(drops)`, or
call the `uniques_*` bridge functions from the drop reference.

## Counts and duplicate protection

Getting several copies of one item is a negative-binomial problem, not a coupon
collector problem.

```python
m.expected_trials_for_item(2, 1 / 750)
m.chance_of_count(2, 1500, 1 / 750, at_least=True)
m.kills_for_count_confidence(2, 1 / 750, 0.5)

m.with_dup_protection_expected(12, 1 / 56)
m.with_dup_protection_completion_chance(12, 1 / 56, trials)
m.with_dup_protection_quantile(12, 1 / 56, q=0.95)
m.compare_protection_models(12, 1 / 56)

m.expected_kills_for_any(item_rates)
m.expected_kills_for_all(item_rates)
m.expected_kills_for_subset(item_rates, target_indices)
```

The `with_dup_protection_*` and `compare_protection_models` functions use exact
negative-binomial formulas. They are deterministic and take no seed. Seeds
belong only on true Monte Carlo functions such as `simulate`,
`simulate_distribution`, `simulate_kills`, and `banked_xp_simulated`.
