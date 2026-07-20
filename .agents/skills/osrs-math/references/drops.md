# Drop and Banked-XP Math Reference

### `drops` — drop-rate math on `wiki.drops()` output

```python
drops = wiki.drops("Abyssal demon", section="Weapons and armour")

m.per_roll_probability(entry)         # float 0-1, from per_roll_fraction or rarity_fraction
m.rolls_per_entry(entry)             # parsed 'rolls' field, default 1
m.avg_quantity(entry)                # (min+max)/2, degrades to parsing quantity string
m.quantity_range(entry)              # (min, max)
m.parse_fraction("6 × 5/30")         # → (5, 30)

m.expected_per_kill(drops)            # [{name, expected_qty, p_at_least_one}]
m.expected_over_kills(drops, kills=1000)
# → [{name, expected_qty, p_at_least_one, expected_range}]
#   expected_range = (5th, 95th) percentile of total quantity (Binomial over kills×rolls)
m.expected_kills_for_item(drops, "Abyssal whip")        # → 512
m.kills_for_confidence(drops, "Abyssal whip", 0.5)      # median kills → 355
m.expected_gp(drops, kills=1000)  # GE price (value proxy) with high_alch fallback
# → {'total_gp', 'per_kill', 'by_item'}
m.drop_summary(drops, kills=1000)    # human-readable table + total expected GP
m.simulate_kills(drops, kills=100, iterations=10000, seed=None)
# → {item_name: SimulationResult} — Monte Carlo distribution per item (numpy-vectorized)

# Drops → collection bridge (per-kill probabilities, independent model)
m.per_kill_probabilities(drops, item_names=None)   # {name: p_kill} = 1-(1-p_roll)^rolls
m.any_drop_probability(drops, kills=1, item_names=None)  # P(≥1 of ANY listed item)
m.uniques_expected_kills(drops, item_names=None)         # E[kills] to collect ALL listed
m.uniques_completion_chance(drops, kills, item_names=None)   # P(all by N kills)
m.uniques_kills_for_confidence(drops, 0.5, item_names=None)  # median kills for the set
```

All of these default `rolls_per_kill=None` — each entry's own `rolls` field is used, so multi-roll bosses work automatically (`expected_kills_for_item(drops, "Tanzanite fang")` → 512, not 1024). Do not add an extra rolls-per-kill override unless intentionally replacing the entry data.

## Drop-input pitfalls

- **Filter multi-version sources before kill math.** Whole-page `wiki.drops()`
  can return one table per monster version. Feeding merged versions to
  `expected_gp`, `expected_over_kills`, or `banked_xp_from_drops` double-counts
  shared drops. Select a version or use a specific HTML section first.
- **Ironman value semantics:** `expected_gp` and `drop_summary` prefer GE
  `price` as a rarity/utility proxy and fall back to `high_alch` when price is
  absent. Pass `price_field='high_alch'` when calculating realizable alch GP.
- **Use machine fractions:** pass canonical `rarity_fraction` or
  `per_roll_fraction`, not comma-formatted display text, into calculations.

### `banking` — joining drops to XP tables

The "banked XP" pattern: join drop entries to an XP-per-unit table, multiply, sum.

```python
# Pure join (no I/O) — testable
m.banked_xp(items, xp_table, default=0.0)
# items: osrswiki.drops() output OR [{name, qty}]
# xp_table: {item_name: xp_per_unit}
# → {'total_xp', 'level_reached', 'by_item': {name: {qty, xp}}, 'unmatched': [names]}

# Over N kills (uses expected_over_kills internally)
m.banked_xp_from_drops(drops_entries, xp_table, kills=320, rolls_per_kill=6)

# Monte Carlo distribution (when you need the range, e.g. Moons completion)
# Shares simulate_kills' sampler and banked_xp's case-insensitive join.
m.banked_xp_simulated(drops_entries, xp_table, kills=320, rolls_per_kill=6,
                       iterations=10000, seed=None)
# → {total_xp_mean, total_xp_stdev, percentile_5/25/50/75/95, level_reached, unmatched, raw}
```

**Convenience fetchers** (these are documented I/O exceptions among the calculation helpers and import `osrswiki` internally; Wiki caching applies. `GIMClient` is the separate live-account I/O subsystem.):

```python
m.bone_xp_table(method="bury", chaos_altar_save=False)  # {bone_name: xp_per_unit}
# methods: 'bury', 'gilded_altar' (3.5x), 'ectofuntus' (4x), 'chaos_temple' (3.5x + 50% save),
#          'libation' (5 XP/shard), 'libation_sunfire' (6 XP/shard)
# On wiki-fetch failure: falls back to a small hardcoded table WITH a loud UserWarning —
# distrust the results when you see it (bones missing from the fallback score 0 XP).
m.prayer_xp("Dragon bones", "chaos_temple", chaos_altar_save=True)  # → 504.0
m.offering_methods()  # [{method, mult, bone_save, effective_mult}]

# Varlamore libation bowl (bless → chisel → sacrifice shards; doesn't fit the
# multiplier model, hence its own fetcher). Keys are UNBLESSED drop names and
# loose shards, so it joins drop tables directly:
m.libation_xp_table(sunfire=False)  # {'Dragon bones': 290.0, 'Sun-kissed bones': 225.0,
                                  #  'Blessed bone shards': 5.0, ...}
```
