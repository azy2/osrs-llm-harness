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

### 2026-07-20 — `resolve_equipment()` rejects documented numeric item IDs

- **Tool:** `osrsdps.DpsClient.resolve_equipment`
- **Input:** `dps.resolve_equipment([10828, 1052, 1706, 28810, 1127, 1187, 4585, 7462, 29286, 26770])`
- **Expected:** Resolve the equipped item IDs, as the DPS client reference documents equipment lists accepting names or IDs.
- **Got:** `TypeError: 'int' object is not subscriptable`.
- **Workaround:** Use `DpsClient.from_gim()` or pass slot-to-ID mappings directly to calculations.
- **Status:** open
- **Fixed:**

### 2026-07-20 — Incoming-damage calc lacks offensive models for some bosses

- **Tool:** `osrsdps.DpsClient.reverse`
- **Inputs:**
  - `dps.reverse(loadout, {"name": "Blood Moon"}, include={"details": True, "hitDist": True})` with the live equipped gear, base Defence 71, Herblore 68, Chivalry, and Moonlight potion.
  - `dps.reverse(loadout, {"name": "Corrupted Hunllef"}, include={"details": True})` with Defence 72, Steel Skin, and full basic corrupted armour.
- **Expected:** Each boss's nonzero incoming accuracy, damage, and DPS model (including Blood Moon's three-hit sequence and Hunllef's ranged/magic attacks).
- **Got:** Both return `npcMaxHit=0`, `npcMaxAttackRoll=0`, `npcAccuracy=0`, and `npcDps=0` with no `userIssues`. The player defence-roll portion is also unusable for Hunllef because no attack style is selected: it reports a gear defence bonus of 0 despite the armour's equal +166 ranged/magic defence.
- **Workaround:** For Hunllef, use `reverse()` against known pure-ranged and pure-magic NPCs to audit the calculator's player defence rolls, then combine those with the live Wiki's Hunllef attack levels/bonuses, attack speed, protected max-hit table, and documented hit-chance formula. No workaround was used for Blood Moon; reporting 0 DPS would be misleading because the live Wiki documents a 4+8+20 three-hit sequence with chained misses.
- **Status:** open
- **Fixed:**

### 2026-07-22 — `GIMClient.stats()` shifts Prayer and Energy values

- **Tool:** `osrs_math.GIMClient.stats`
- **Input:** `GIMClient().stats()` for the live account
- **Expected:** Hitpoints 78, Prayer 63, and the live run-energy value in their labelled fields (Prayer independently verified with `GIMClient().skill("Prayer")`).
- **Got:** `HP: 78  Prayer: 78  Energy: 63  World: 63  Pos: (1253, 3741)`; Hitpoints is repeated as Prayer and Prayer is reported as Energy.
- **Workaround:** Use `GIMClient.skill()` for skill levels and do not rely on `stats()` for run energy.
- **Status:** fixed
- **Fixed:** 2026-07-22 — updated the decoder for the current seven-field tracker schema (`current/max HP`, `current/max Prayer`, world, energy, trailing metadata), while retaining compatibility with legacy four-field payloads.

### 2026-07-22 — Nix dev shell provides incompatible Yarn 1 for DPS vendor

- **Tool:** DPS vendor setup (`yarn install` in `vendor/osrs-dps-calc`)
- **Input:** `yarn --cwd vendor/osrs-dps-calc install --immutable` in the checked-in Nix/direnv environment
- **Expected:** Install the pinned upstream calculator's dependencies using its declared Yarn 4.9.2 release.
- **Got:** Yarn 1.22.22 refuses to run because upstream declares `packageManager: yarn@4.9.2`; the dev shell's `corepack yarn` also resolves to Yarn 1.22.22.
- **Workaround:** Run the repository's vendored release directly: `node vendor/osrs-dps-calc/.yarn/releases/yarn-4.9.2.cjs --cwd vendor/osrs-dps-calc install --immutable`.
- **Status:** open
- **Fixed:**

### 2026-07-24 — Incoming-damage calc returns no model for Skotizo

- **Tool:** `osrsdps.DpsClient.reverse`
- **Input:** `dps.reverse(loadout, {"name": "Skotizo"})` with the live equipped gear, 74 Defence, no prayers, and a super combat potion.
- **Expected:** A nonzero incoming damage model for estimating Skotizo sustain.
- **Got:** `npcMaxHit=0`, `npcMaxAttackRoll=0`, and `npcDps=None` with no `userIssues`; Skotizo's special attacks are not represented.
- **Workaround:** Use the DPS calculator only for outgoing TTK; do not claim calculated incoming damage or sustainability for Skotizo.
- **Status:** open
- **Fixed:**

### 2026-07-27 — GIMClient omits Sailing from live skill data

- **Tool:** `osrs_math.GIMClient`
- **Input:** `GIMClient().fetch()` / `GIMClient().skill("sailing")`
- **Expected:** Current Sailing level and XP for charting-access calculations.
- **Got:** `fetch()` returned only the 23 pre-Sailing skills; `skill("sailing")` returned `No skill matching 'sailing'`.
- **Workaround:** Use the live Wiki for charting requirements/rewards, but the account-specific accessible total and resulting level cannot be determined until Sailing data is exposed or the current Sailing level is supplied.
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

### 2026-07-23 — CI vendors a stale DPS calculator revision

- **Tool:** GitHub Actions CI / DPS sidecar build
- **Input:** Push commit `45c099a`, which updated `dps_calc/build.py` and `dps_calc/sidecar.mts` to calculator revision `c3831b09b78a24a639d04a1a45f484eaad810d00`.
- **Expected:** CI vendors that revision and reproduces the locally built sidecar's test results.
- **Got:** `.github/workflows/ci.yml` still vendored revision `32815ff6cd2dfdd4fb6e17491f5cfdba7ba809d1`, so the new Master wand test expected the updated 10% magic-damage data but got the old revision's `maxHit=30` instead of `33` on both Linux and Windows.
- **Workaround:** Run the focused test against the correctly pinned local vendor checkout.
- **Status:** fixed
- **Fixed:** 2026-07-23 — synchronized the workflow's `CALC_REV` with the build and sidecar revision.

### 2026-03-24 — osrsdps ignores manually cast spells

- **Tool:** `osrsdps.DpsClient.dps` / `from_gim` / raw calc
- **Input:** `DpsClient().from_gim({'name':'Hellhound','version':'Level 122'}, spell='Dark demonbane', buffs={'onSlayerTask':True})`
- **Expected:** Dark Demonbane magic calculation (base max hit 30, 5-tick autocast), with demonbane/task modifiers.
- **Got:** Master wand melee Bash calculation (`maxHit=12`, `attackSpeedTicks=4`, `combatStyle=Bash`); `markOfDarknessSpell` also has no effect. The same occurs through a raw calc request containing `spell: 'Dark demonbane'`.
- **Workaround:** use live-Wiki-verified spell/monster/equipment inputs and independently model per-cast damage/accuracy until the sidecar's spell handling is fixed.
- **Status:** fixed
- **Fixed:** 2026-03-24 — supplying `spell` now selects the 5-tick Manual Cast magic style by default (with explicit autocast styles still supported), so spell and demonbane/Mark of Darkness modifiers reach the calculator.

### 2026-08-18 — Missing Secret Service backend is reported as missing GIM credentials

- **Tool:** `osrs_math.GIMClient` / `osrs_math.credstore.load_gim_credentials`
- **Input:** `GIMClient()` in a desktop session with a valid `osrs-harness`/`gim` Secret Service entry but without `secret-tool` on `PATH`.
- **Expected:** An actionable `SecretStoreError` explaining that `secret-tool` is unavailable or that the project dev shell must be entered.
- **Got:** `load_gim_credentials()` suppresses the backend error and `GIMClient()` raises `MissingCredentialsError: GIM credentials not configured`, incorrectly implying that the saved entry does not exist.
- **Workaround:** Run the account query through `nix develop -c python3`; the dev shell provides `libsecret`, and the existing credential loads successfully.
- **Status:** open
- **Fixed:**
