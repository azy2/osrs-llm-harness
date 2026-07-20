# Farming and Jagex Interpolation Reference

### `jagex_interp` — the 256-fraction interpolation (farming/yield/success)

Jagex uses the *same* linear interpolation for every chance-based skill mechanic. The formula:

```
raw = floor((low*(99-level) + high*(level-1)) / 98)
chance = raw / 256
```

The CTS constants (`low`, `high`) are game data — look them up from the wiki Lua module (`wiki.wikitext("Module:Herb Farming calculator")`, etc.) and pass them in. **The formula is the repeated part; the constants are the one-off lookup.** Wiki prose often rounds these 256-based chances (for example, displaying 150/256 as 59%), so use the Lua constants rather than reversing a rounded percentage.

```python
m.raw_interp(39, 80, 99)           # → 80 (the raw numerator)
m.interp_chance(39, 80, 99)        # → 0.3125 (bare, no modifiers)

m.chance_to_save(low, high, level,
                 item_bonus=0.0,         # magic secateurs +0.1
                 flat_bonus=0,           # Kandarin diary +10/13/17/25
                 multiplicative_bonus=0.0)  # Attas plant +0.05
# Modifier order: item (mult, floored) → flat (add) → mult (floored) → interpolate

m.yield_from_lives(low, high, level, lives, ...)  # lives / (1 - save)
# lives: 3 (no compost) ... 6 (ultracompost)
# e.g. m.yield_from_lives(150, 210, 99, lives=5) → 27.8 (giant seaweed, supercompost)

m.expected_actions_until_failure(save_chance, starting_lives)
```
