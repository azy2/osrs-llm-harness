# Drop and banked-XP math reference

## Drop entries

These functions consume `wiki.drops()` output:

```python
drops = wiki.drops("Abyssal demon", section="Weapons and armour")

m.per_roll_probability(entry)
m.rolls_per_entry(entry)
m.avg_quantity(entry)
m.quantity_range(entry)
m.parse_fraction("6 × 5/30")               # (5, 30)

m.expected_per_kill(drops)
m.expected_over_kills(drops, kills=1000)
m.expected_kills_for_item(drops, "Abyssal whip")
m.kills_for_confidence(drops, "Abyssal whip", 0.5)
m.expected_gp(drops, kills=1000)
m.drop_summary(drops, kills=1000)
m.simulate_kills(drops, kills=100, iterations=10_000, seed=None)
```

`expected_over_kills` includes an expected quantity, probability of at least
one drop, and a 5th-to-95th percentile quantity range for each item.

By default, each function reads the entry's own `rolls` value. This handles
multi-roll encounters without an override. Supply `rolls_per_kill` only when
intentionally replacing the entry data.

## Collection bridge

Use these functions when several entries can drop independently on one kill:

```python
m.per_kill_probabilities(drops, item_names=None)
m.any_drop_probability(drops, kills=1, item_names=None)
m.uniques_expected_kills(drops, item_names=None)
m.uniques_completion_chance(drops, kills, item_names=None)
m.uniques_kills_for_confidence(drops, 0.5, item_names=None)
```

## Input checks

- Filter a whole-page drop result to the intended monster version before kill
  math. Combining version tables double-counts shared drops.
- `expected_gp` and `drop_summary` prefer GE `price` as a rarity or utility
  proxy and fall back to `high_alch`. Pass `price_field='high_alch'` for
  realizable ironman alch value.
- Feed `rarity_fraction` or `per_roll_fraction` to math functions. Display
  fractions may contain commas and annotations.

## Banked XP

Banked XP joins item quantities to an XP-per-unit table:

```python
m.banked_xp(items, xp_table, default=0.0)
m.banked_xp_from_drops(drops, xp_table, kills=320, rolls_per_kill=6)
m.banked_xp_simulated(
    drops,
    xp_table,
    kills=320,
    rolls_per_kill=6,
    iterations=10_000,
    seed=None,
)
```

`banked_xp` is a pure join and reports total XP, resulting level, per-item XP,
and unmatched names. The simulated form reports distribution percentiles and
shares the `simulate_kills` sampler.

## Prayer XP helpers

These convenience functions fetch Wiki data internally and use its cache:

```python
m.bone_xp_table(method="bury", chaos_altar_save=False)
m.prayer_xp("Dragon bones", "chaos_temple", chaos_altar_save=True)
m.offering_methods()
m.libation_xp_table(sunfire=False)
```

`bone_xp_table` supports `bury`, `gilded_altar`, `ectofuntus`,
`chaos_temple`, `libation`, and `libation_sunfire`. If its Wiki fetch fails, it
uses a small hardcoded table and emits `UserWarning`; missing bones then score
zero XP, so treat that result as incomplete.

`libation_xp_table` returns keys matching unblessed drop names and loose
shards, which lets it join drop tables directly.
