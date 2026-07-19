# Tooling Failures & Gaps Log

A running log of every time a tool failed, returned wrong/missing data, or lacked
a needed capability. This is the backlog for future development work on the tooling
itself. See `AGENTS.md` → "Tooling Failures & Gaps Log" for how to use this file.

**Rules:** Append, don't overwrite. One entry per failure. Be specific (exact input,
expected vs. got, workaround). Note when fixed (don't delete).

---

### 2026-07-18 — parse_rarity corrupts fractions with comma thousands separators

- **Tool:** osrswiki.extractors.parse_rarity (`_MULTI_ROLL_RE` / `_PLAIN_FRACTION_RE`, extractors.py:449-451)
- **Input:** `parse_rarity("2 × 1/1,024")` (Zulrah uniques), `parse_rarity("1/1,024")`
- **Expected:** `(2, "1/1,024", 0.0977)` / `(1, "1/1,024", 0.0977)`
- **Got:** `(2, "1/1", 100.0)` / `(1, "1/1,024", 100.0)` — `(\d+)` stops at the comma, so the denominator becomes 1 and the percent 100.0.
- **Impact:** CRITICAL data corruption in the flagship workflow: `wiki.drops("Zulrah", section="Uniques")` → `osrs_math.expected_kills_for_item(drops, "Tanzanite fang")` returns **1.0 kills** (should be ~512). Any drop with a comma'd denominator (all 1/1,024-class uniques, DT2 bosses, etc.) is affected; multi-roll entries also get a corrupted `per_roll_fraction` string.
- **Status:** fixed
- **Fixed:** 2026-07-18 — `_MULTI_ROLL_RE`/`_PLAIN_FRACTION_RE` now accept comma thousands (`(\d[\d,]*)`, stripped before computing); `per_roll_fraction` is emitted comma-free (canonical form). Same bug fixed in `osrs_math.drops.parse_fraction`. Tests: `test_multi_roll_comma_thousands`, `test_plain_fraction_comma_thousands`, `test_zulrah_fang_rate_not_corrupted`, `test_zulrah_expected_kills_downstream` (expected_kills 512, median 355).

### 2026-07-13 — wiki.extract() returns first match when section names are duplicated

- **Tool:** osrswiki.Wiki.extract
- **Input:** `wiki.extract("Karamja Diary", section="Rewards")` — the page has 4 sections named "Rewards" (one per diary tier: Easy, Medium, Hard, Elite).
- **Expected:** Ability to target a specific instance by tier, or at minimum a warning that multiple sections matched.
- **Got:** The first "Rewards" section (Easy tier) returned silently, with no indication there were 3 more.
- **Workaround:** Used `wiki.wikitext("Karamja Diary")` and regex-grepped for lamp lines (which appear in all 4 reward sections). For structured extraction, queried each diary page's wikitext individually.
- **Impact:** This hit every diary page (all 12 regions have 4 duplicate "Rewards" sections). The same pattern could affect any wiki page with repeated section names.
- **Status:** fixed
- **Fixed:** 2026-07-13 — `_split_extract` now keys by section *index* (not name) and finds each header forward from the previous section's position, so duplicate names no longer collide (numeric indices also returned the wrong section before — now fixed). Added `section_indices(title, name)` for discovery and an `occurrence=N` param (1-based, document order) to `extract`/`tables`/`drops`/`wikitext`/`html`/`section_index` to target a specific instance. Ambiguous-by-name calls emit a `UserWarning` and return the first match (back-compat) rather than silently returning wrong data. Tests: `TestDuplicateSections`.

### 2026-07-19 — DPS calc requires manual version disambiguation even when all versions are stat-identical

- **Tool:** osrsdps.DpsClient (sidecar equipment resolution)
- **Input:** `equipment={"neck": "Amulet of glory"}` — charge variants (1–6, uncharged) all share identical combat stats; the number of charges doesn't affect ranged accuracy, strength, or prayer bonus.
- **Expected:** Auto-resolve to any matching version (or the first one) when all candidates have identical combat stats. At minimum, the error message should say "stats are identical, pick any."
- **Got:** `DpsError: Ambiguous equipment 'Amulet of glory': 7 matches (…). Pass {name, version} to disambiguate.` — then a separate `lookup_equipment()` call was needed to discover that versions are keyed by numeric strings (`"3"`) rather than the display names in the error (`"Amulet of glory (3)"`).
- **Impact:** Extra round-trips for every charged jewellery piece (glory, ring of wealth, skills necklace, combat bracelet, etc.) — all of which have identical stats across charge levels. The version identifiers also don't match the display names in the error message, adding friction.
- **Status:** open

### 2026-07-19 — DPS calc doesn't default ranged weapons to rapid attack style

- **Tool:** osrsdps.DpsClient
- **Input:** `dps.dps("Gemstone crab", equipment={…}, skills={"ranged": 67})` with a hunters' sunlight crossbow — no `style` specified.
- **Expected:** Rapid style selected by default (the universal choice for ranged training; every DPS discussion in the game assumes rapid unless stated otherwise).
- **Got:** The weapon's first/accurate style was used (4-tick, max 15), producing DPS ~3.09. Rapid gives 3-tick max 14 with DPS ~3.85 — a ~25% DPS difference. The user had to explicitly say "make sure it's on rapid."
- **Impact:** Every ranged DPS query silently produces wrong (low) numbers unless the caller remembers to set `style="rapid"` every time. This is the easiest oversight in the API and produces answers that are 20-25% off for fast weapons.
- **Status:** open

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