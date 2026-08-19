---
name: osrs-math
description: Calculate OSRS probability, drops, collection completion, XP, ticks, farming yield, and banked XP with tested local functions. Use after verifying game-data inputs with osrs-wiki.
---

# OSRS math

Use `osrs_math` instead of reimplementing its formulas.

```python
import osrs_math as m
```

## Workflow

1. Verify rates, mechanics, XP values, and interpolation constants with
   `osrs-wiki`. Load `osrs-account` when player state matters.
2. Choose the probability model explicitly. Separate counts of one item
   (negative binomial), mutually exclusive set drops (weighted coupon
   collector), and independent per-kill drops.
3. Run the narrowest library function that matches the question.
4. Check units, rate semantics, version filters, roll counts, and value fields.
   Investigate surprising output before reporting it.
5. For combat-derived inputs, run `osrs-dps` first and include noncombat
   downtime before converting results to hourly rates.

The calculation is complete when every game-data input is sourced, the model
and units match the mechanic, and the result passes a sanity check.

## Reference triggers

- Read [references/probability.md](references/probability.md) for probability,
  simulation, set completion, and duplicate protection.
- Read [references/drops.md](references/drops.md) for drop math, expected value,
  banked XP, and prayer joins.
- Read [references/xp.md](references/xp.md) for XP planning and ticks.
- Read [references/farming.md](references/farming.md) for Jagex interpolation
  and yield.
- Read [references/cli.md](references/cli.md) when the command line is the
  shortest path.
