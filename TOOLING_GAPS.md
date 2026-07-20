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

### 2026-07-19 — DPS sidecar defaults every monster's HP to 150 for TTK (defeats its own max-HP fallback); `ttkSeconds` is wrong for any monster above 150 HP

- **Tool:** osrsdps.DpsClient — `ttkSeconds` field (from `dps.dps()`) and `ttkSecondsExpected` / `monster.hp` (from `dps.ttk()`). Root cause is in the **sidecar**, not the vendored game data.
- **Input:** `dps.dps("Mutated bloodveld", skills={"ranged":70}, equipment=…, style="rapid", buffs={"onSlayerTask":True})` — no `inputs` passed. Same for `dps.ttk(loadout, {"name":"Mutated bloodveld"})`.
- **Expected:** Mutated Bloodveld (id 7276) is **170 HP** in both the vendored data (`vendor/osrs-dps-calc/cdn/json/monsters.json` → `skills.hp=170`) AND the live wiki (`wiki.monster_data` + `wiki.monster()` both `170`). With no explicit `monsterCurrentHp`, the sidecar should fall back to the monster's max HP (170), so `ttkSeconds` reflects a 170-HP kill.
- **Got:** `ttkSeconds` = 34.870s, which is the correct TTK for a **150-HP** monster (DP/MC ground truth: E[attacks]@150=19.37 → 34.87s; E[attacks]@170=21.87 → 39.36s). `dps.ttk()`'s response literally returns `"monster":{"id":7276,"name":"Mutated Bloodveld","hp":150}`. The vendored data is NOT stale — it says 170. The 150 comes from the sidecar's `buildMonster` (`dps_calc/sidecar.mts:311-313`):
  ```ts
  const monster = merge({}, base, { inputs: INITIAL_MONSTER_INPUTS }) as Monster;   // seeds monsterCurrentHp=150
  if (spec.inputs) monster.inputs = merge({}, monster.inputs, spec.inputs);
  monster.inputs.monsterCurrentHp = monster.inputs.monsterCurrentHp || monster.skills.hp;  // `||` never fires — 150 is truthy
  ```
  `INITIAL_MONSTER_INPUTS` (`vendor/osrs-dps-calc/src/lib/Monsters.ts:40`) hardcodes `monsterCurrentHp: 150`. Because the fallback uses truthy `||` (not null-check), the pre-seeded `150` wins and `monster.skills.hp` (170) is never reached. The website doesn't hit this because its React UI sets `monsterCurrentHp` to the selected monster's max HP via a different code path. The calc DOES clamp `monsterCurrentHp` to `≤ skills.hp` on the high end (passing 1000 → same as 170) and respects values below max (passing 50 → 12.4s, modelling a partial-HP monster), so only the **default** is broken.
- **Impact:** `ttkSeconds` is silently wrong for **every monster whose max HP > 150** — mutated bloodveld (170), most bosses, high-HP slayer monsters. Monsters with max HP ≤ 150 are accidentally correct (the 150 seed gets clamped down to their real max). This is what blew up the bolt-count estimate: AGENTS.md's `Kills/hr = 3600 / r['ttkSeconds']` recipe steered toward trusting the field → ~19.4 attacks/kill instead of the true 21.9. NOTE: `dps`, `accuracy`, `maxHit`, and `hitDist` are all **HP-independent and correct** (verified identical across `monsterCurrentHp` = 1, 50, 150, 170, 1000) — they depend on the monster's defence and the player's stats, not its HP. So only `ttkSeconds` (and kills/hr derived from it) is poisoned; the `hitDist`-based final answer was unaffected.
- **Workaround (caller):** Pass the real HP explicitly: `dps.dps({"name":…, "inputs":{"monsterCurrentHp": wiki.monster_data(name)[0]["hitpoints"]}}, …)`. Confirmed: passing 170 yields `ttkSeconds=39.361`, exactly matching an independent absorbing-Markov DP over the calc's own `hitDist` (with the miss self-loop handled: `E[h]=(1+Σ_{d≥1} p[d]·E[max(0,h-d)])/(1-p[0])`). Or sidestep entirely: pull `hitDist` via `include={"hitDist":True}` (HP-independent) and compute expected-attacks-to-drain-Hp yourself with `osrs_math.simulate()` or that DP, using the **wiki's** HP. The `dps.ttk()` response exposes the resolved HP as `monster.hp` — a one-line sanity check `dps.ttk(...)['monster']['hp'] == wiki.monster_data(name)[0]['hitpoints']` catches the mismatch immediately.
- **Fix (sidecar, one-liner):** in `dps_calc/sidecar.mts` `buildMonster`, replace the truthy-fallback with an explicit caller-or-max default that ignores the seeded 150: `monster.inputs.monsterCurrentHp = spec.inputs?.monsterCurrentHp ?? monster.skills.hp;` — i.e. drop the `INITIAL_MONSTER_INPUTS.monsterCurrentHp` merge contribution for this field and default to the monster's real max HP. (Alternatively remove `monsterCurrentHp: 150` from `INITIAL_MONSTER_INPUTS` so the existing `||` fallback works.) Requires a sidecar rebuild (`dps_calc/build.sh`).
- **Fix (applied 2026-07-19):** `dps_calc/sidecar.mts:313` `buildMonster` — replaced the truthy fallback `monster.inputs.monsterCurrentHp || monster.skills.hp` with `spec.inputs?.monsterCurrentHp ?? monster.skills.hp` (defaults to the monster's real max HP; explicit partial-HP input still overrides; high values still clamp to max). Bundle rebuilt via `dps_calc/build.py`. Regression test `test_monster_hp_defaults_to_max_not_150_seed` in `tests/test_osrsdps.py` asserts: `dps.ttk()` reports `monster.hp == 170` for Mutated Bloodveld (and 460 for Vorkath), default `ttkSeconds` == explicit-max-HP `ttkSeconds` > explicit-150-HP `ttkSeconds`, partial-HP (50) gives lower TTK, and HP-independent fields (`dps`/`accuracy`/`maxHit`) are identical across HP inputs. Full suite green (25 passed).
- **Status:** fixed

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