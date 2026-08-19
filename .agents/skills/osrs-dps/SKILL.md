---
name: osrs-dps
description: Calculate OSRS max hits, accuracy, DPS, TTK, special attacks, gear comparisons, and incoming damage with the local Wiki DPS engine. Use for every combat calculation.
---

# OSRS DPS

Use `osrsdps.DpsClient` for combat math. Its engine and game data are pinned, so
current monster, equipment, and mechanic facts still come from `osrs-wiki`.
Load `osrs-account` when player levels or owned equipment matter.

## Workflow

1. Verify current inputs with `osrs-wiki`, especially for new or rebalanced
   content. Report any mismatch between the live Wiki and pinned calculator.
2. Create one `DpsClient` for the session. Prefer exact item IDs, including IDs
   returned by `GIMClient`.
3. Resolve ambiguous equipment, styles, and monster versions before comparing
   results.
4. Inspect `userIssues`, `resolvedEquipment`, and `combatStyle` on every result.
   A result with an unresolved issue is not ready to report.
5. State the assumptions that affect the answer, such as style, boosts,
   prayers, task status, monster version, current HP, defence reductions, and
   raid scaling.
6. Request `include={'details': True}` when the explanation depends on the
   calculation path.
7. Use `osrs-math` for probability and rate conversions. Add respawn, travel,
   banking, phase transitions, and mechanics before presenting practical
   kills per hour.

The calculation is complete when its inputs are current, resolution fields and
warnings have been checked, and all material assumptions are stated.

## Reference trigger

Read [references/dps-client.md](references/dps-client.md) for request types,
player and monster specs, resolution behavior, result fields, and process
lifecycle.
