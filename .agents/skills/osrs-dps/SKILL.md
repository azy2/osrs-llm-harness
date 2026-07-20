---
name: osrs-dps
description: Headless OSRS Wiki DPS calculator for max hits, accuracy, DPS, TTK, special attacks, gear comparisons, and incoming damage. Use for every combat calculation.
---

# OSRS DPS

Use the local `osrsdps.DpsClient`, not remembered combat formulas, for combat
comparisons and calculations. Verify monster and mechanic context with
`osrs-wiki`; use `osrs-account` when live levels or equipment matter.

## Required workflow

1. Remember that the calculator and its game data are pinned, not live. Verify
   current equipment, monster stats, and changed mechanics with `osrs-wiki`,
   especially for recently added or rebalanced content.
2. Create one `DpsClient` per multi-call session.
3. Resolve ambiguous equipment or monsters before relying on a result.
4. Prefer exact item IDs when available, especially from `GIMClient`.
5. Inspect `userIssues`, `resolvedEquipment`, and `combatStyle` on every result.
6. State relevant assumptions: styles, potions, prayers, task status, monster
   version, current HP, defence reductions, and raid scaling.
7. Use `include={'details': True}` when explaining why numbers differ.
8. Use `osrs-math` for downstream probability, drops/hour, or time estimates,
   and account for respawn, travel, banking, mechanics, and other downtime.

## Reference

Read [references/dps-client.md](references/dps-client.md) for the complete API,
player and monster specs, equipment behavior, caveats, and process lifecycle.
