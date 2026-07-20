---
name: osrs-math
description: Tested OSRS probability, drop, collection, XP, tick, farming-yield, and banked-XP calculations. Use after verifying all game-data inputs with osrs-wiki.
---

# OSRS Math

Prefer `osrs_math` to hand-implementing formulas. Its calculation functions and
universal XP table are tested, but selecting the wrong model or supplying bad
inputs still produces a bad answer; investigate surprising output rather than
treating the library as infallible. Item rates, mechanics, XP rates, and
interpolation constants are live game data and must first be verified with
`osrs-wiki`.

```python
import osrs_math as m
```

Select the correct probability model deliberately. In particular, distinguish
one item count (negative binomial), mutually exclusive set drops (weighted
coupon collector), and independently possible per-kill drops.

## References

- [references/probability.md](references/probability.md): probability,
  simulation, collection completion, and duplicate protection.
- [references/drops.md](references/drops.md): drop-table math, expected value,
  banked XP, and prayer joins.
- [references/xp.md](references/xp.md): XP/level planning and game ticks.
- [references/farming.md](references/farming.md): Jagex interpolation and yield.
- [references/cli.md](references/cli.md): command-line examples for all areas.

For calculations using this player's state, load `osrs-account` first. For
combat outputs, use `osrs-dps`, then use this skill for downstream rates.
