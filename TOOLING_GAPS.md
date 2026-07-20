# Tooling Failures & Gaps Log

A running log of every time a tool failed, returned wrong/missing data, or lacked
a needed capability. This is the backlog for future development work on the tooling
itself. See `AGENTS.md` → "Tooling Failures & Gaps Log" for how to use this file.

**Rules:** Append, don't overwrite. One entry per failure. Be specific (exact input,
expected vs. got, workaround). Note when fixed (don't delete).

---

### 2026-07-19 — DPS calc requires manual version disambiguation even when all versions are stat-identical

- **Tool:** osrsdps.DpsClient (sidecar equipment resolution)
- **Input:** `equipment={"neck": "Amulet of glory"}` — charge variants (1–6, uncharged) all share identical combat stats; the number of charges doesn't affect ranged accuracy, strength, or prayer bonus.
- **Expected:** Auto-resolve to any matching version (or the first one) when all candidates have identical combat stats. At minimum, the error message should say "stats are identical, pick any."
- **Got:** `DpsError: Ambiguous equipment 'Amulet of glory': 7 matches (…). Pass {name, version} to disambiguate.` — then a separate `lookup_equipment()` call was needed to discover that versions are keyed by numeric strings (`"3"`) rather than the display names in the error (`"Amulet of glory (3)"`).
- **Impact:** Extra round-trips for every charged jewellery piece (glory, ring of wealth, skills necklace, combat bracelet, etc.) — all of which have identical stats across charge levels. The version identifiers also don't match the display names in the error message, adding friction.
- **Status:** fixed
- **Fixed:** 2026-07-20 — equipment variants now resolve through the calc's authoritative `EquipmentAliases` families, with a combat-stat-identity fallback for newly added variants. The canonical alias ID is selected automatically; full display names such as `Amulet of glory (3)` are accepted; `lookup_equipment()` now returns display names and ready-to-use exact ID specs; every result exposes `resolvedEquipment`.

### 2026-07-19 — DPS calc doesn't default ranged weapons to rapid attack style

- **Tool:** osrsdps.DpsClient
- **Input:** `dps.dps("Gemstone crab", equipment={…}, skills={"ranged": 67})` with a hunters' sunlight crossbow — no `style` specified.
- **Expected:** Rapid style selected by default (the universal choice for ranged training; every DPS discussion in the game assumes rapid unless stated otherwise).
- **Got:** The weapon's first/accurate style was used (4-tick, max 15), producing DPS ~3.09. Rapid gives 3-tick max 14 with DPS ~3.85 — a ~25% DPS difference. The user had to explicitly say "make sure it's on rapid."
- **Impact:** Every ranged DPS query silently produces wrong (low) numbers unless the caller remembers to set `style="rapid"` every time. This is the easiest oversight in the API and produces answers that are 20-25% off for fast weapons.
- **Status:** fixed
- **Fixed:** 2026-07-20 — standard bows, crossbows, and thrown weapons now default to Rapid while an explicit `style=` still overrides. Results expose `combatStyle`, and `resolve_equipment()` reports the selected default plus all available styles.

<!-- Template — copy this for a new entry:

### YYYY-MM-DD — <short title>

- **Tool:** osrswiki.drops / osrs_math.* / GIMClient.* / ...
- **Input:** `wiki.drops("Some Boss", section="Weird table")`
- **Expected:** <what you wanted>
- **Got:** <what actually came back>
- **Workaround:** <how you answered the user anyway>
- **Status:** open
- **Fixed:** (blank until fixed; then: `YYYY-MM-DD — <one-line fix>`)

-->
