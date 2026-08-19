# Farming and Jagex interpolation reference

## The 256-point interpolation

Jagex uses this linear interpolation for many chance-based skill mechanics:

```text
raw = floor((low * (99 - level) + high * (level - 1)) / 98)
chance = raw / 256
```

The formula is reusable; `low` and `high` are current game data. Read them from
the relevant Wiki Lua module, such as
`wiki.wikitext("Module:Herb Farming calculator")`. Wiki prose often rounds
256-based chances, so do not reconstruct constants from a displayed percent.

```python
m.raw_interp(39, 80, 99)       # 80
m.interp_chance(39, 80, 99)    # 0.3125

m.chance_to_save(
    low,
    high,
    level,
    item_bonus=0.0,
    flat_bonus=0,
    multiplicative_bonus=0.0,
)

m.yield_from_lives(low, high, level, lives, ...)
m.expected_actions_until_failure(save_chance, starting_lives)
```

`chance_to_save` applies modifiers in this order: item multiplier and floor,
flat addition, multiplicative bonus and floor, then interpolation. Verify each
modifier and the player's diary state before passing it.

For crops with depletion lives, expected yield is
`lives / (1 - save_chance)`. Compost commonly supplies three through six
lives, but the actual mechanic and chosen compost remain Wiki inputs.
