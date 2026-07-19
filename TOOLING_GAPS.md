# Tooling Failures & Gaps Log

A running log of every time a tool failed, returned wrong/missing data, or lacked
a needed capability. This is the backlog for future development work on the tooling
itself. See `AGENTS.md` → "Tooling Failures & Gaps Log" for how to use this file.

**Rules:** Append, don't overwrite. One entry per failure. Be specific (exact input,
expected vs. got, workaround). Note when fixed (don't delete).

---

### 2026-07-13 — wiki.extract() returns first match when section names are duplicated

- **Tool:** osrswiki.Wiki.extract
- **Input:** `wiki.extract("Karamja Diary", section="Rewards")` — the page has 4 sections named "Rewards" (one per diary tier: Easy, Medium, Hard, Elite).
- **Expected:** Ability to target a specific instance by tier, or at minimum a warning that multiple sections matched.
- **Got:** The first "Rewards" section (Easy tier) returned silently, with no indication there were 3 more.
- **Workaround:** Used `wiki.wikitext("Karamja Diary")` and regex-grepped for lamp lines (which appear in all 4 reward sections). For structured extraction, queried each diary page's wikitext individually.
- **Impact:** This hit every diary page (all 12 regions have 4 duplicate "Rewards" sections). The same pattern could affect any wiki page with repeated section names.
- **Status:** open
- **Fixed:** 2026-07-13 — `_split_extract` now keys by section *index* (not name) and finds each header forward from the previous section's position, so duplicate names no longer collide (numeric indices also returned the wrong section before — now fixed). Added `section_indices(title, name)` for discovery and an `occurrence=N` param (1-based, document order) to `extract`/`tables`/`drops`/`wikitext`/`html`/`section_index` to target a specific instance. Ambiguous-by-name calls emit a `UserWarning` and return the first match (back-compat) rather than silently returning wrong data. Tests: `TestDuplicateSections`.

### 2026-07-13 — wiki.tables() on Achievement Diary/Rewards returns truncated cell text

- **Tool:** osrswiki.Wiki.tables
- **Input:** `wiki.tables("Achievement Diary/Rewards")` — the summary page that lists all diary-tier rewards as a comparison table.
- **Expected:** Full cell text like "1 Antique lamp worth 2,500 experience in any skill of at least level 30".
- **Got:** Cell text truncated mid-word: "Desert amulet 1 1 Antique lamp worth 2,..." and "Desert amulet 3 1 Antique lamp worth 15...". The XP amounts (2,500 / 7,500 / 15,000 / 50,000) and level requirements were cut off.
- **Workaround:** Fell back to `wiki.wikitext()` on each individual diary page (Desert Diary, Falador Diary, etc.) to extract lamp lines directly.
- **Impact:** The summary page exists precisely for this kind of cross-region comparison, so the truncation defeats its main use. The per-page workaround requires N queries instead of 1.
- **Status:** open
- **Fixed:** 2026-07-13 — Not a parser bug: raw `cell.text` and `to_dicts()` always returned full text; only `to_markdown()` truncated at 40 chars. Bumped default `max_col_width` 40→120 (with `…` marker) and documented in AGENTS.md that `to_dicts()` gives full untruncated cell text while `to_markdown()` is a compact preview (`max_col_width=None` disables truncation). Tests: `test_markdown_truncates_long_cells_with_ellipsis`, `test_markdown_no_truncation_when_none`, `test_to_dicts_returns_full_untruncated_text`.

### 2026-07-13 — Inline Python via nix-shell --run causes shell quoting hell

- **Tool:** Workflow / AGENTS.md guidance
- **Input:** Inline Python wrapped in `nix-shell -p python3 --run 'python3 -c "..."'` with f-strings, parentheses, or curly braces in strings.
- **Expected:** Reliable execution.
- **Got:** Shell syntax errors from: f-string dict lookups (`f'{"key"]'`), parentheses in strings triggering shell parsing, box-drawing characters in strings, and format specifiers with commas (`%8,d`). Required 4-5 retries per non-trivial script. Had to write scripts to temporary files instead.
- **Workaround:** Write Python to a file, run it, delete it. Or use heredoc: `python3 << 'PYEOF' ... PYEOF` (which avoids shell interpolation entirely).
- **Root cause:** The direnv/flake.nix environment already provides `python3` on PATH — the `nix-shell -p` wrapper is redundant in this project. Dropping it and using a bare `python3` heredoc would eliminate the quoting problem entirely.
- **Status:** open
- **Fixed:** 2026-07-13 — Added a "Running Python scripts in this project" section to the OSRS `AGENTS.md` (python3 is on PATH via direnv; never use the `nix-shell -p python3 --run 'python3 -c ...'` wrapper; prefer `python3 << 'PYEOF' … PYEOF` quoted heredocs or temp files). Also updated the **global** `~/.pi/agent/AGENTS.md` "Running one-off tools with nix-shell -p" section to (a) tell the agent to `which python3` and skip the wrapper when a project already provides Python, and (b) recommend quoted heredocs/temp-files over inline `python3 -c` across all projects. (The earlier "Fixed" note on this entry was inaccurate — no section had actually been added.)

### 2026-07-13 — Quest experience rewards "Skill choice" table doesn't distinguish lamp types

- **Tool:** osrswiki.Wiki.tables on "Quest experience rewards" / wiki data quality
- **Input:** `wiki.tables("Quest experience rewards", section="Skill choice")`
- **Expected:** The "Skills available" column should reliably indicate whether a lamp is "any skill", "combat only", or restricted to specific skills, so I can programmatically determine which lamps are usable on Herblore/Slayer.
- **Got:** Inconsistent column: some entries say "Any skill above N", some say "Combat", some say specific skill names ("Agility, Fletching, Smithing, Thieving"), and some are **blank** (e.g., Dream Mentor, The Final Dawn). Blank entries require a per-quest `wiki.extract(title, section="Rewards")` to disambiguate — ~15 extra wiki queries for this session.
- **Workaround:** For each blank entry, fetched the quest's individual Rewards section and grepped for lamp/experience wording. Combat-only lamps say things like "combat skill of a player's choosing" or list specific combat skills. Any-skill lamps say "any skill" or "skill of your choice" without restriction.
- **Impact:** This is actually a wiki content problem — the table is hand-maintained and different editors used different conventions. The parser correctly returns whatever the table contains. But the downstream effect is that you can't answer "which lamps can go on skill X" from this table alone — you need per-quest lookups for roughly half the entries.
- **Status:** won't-fix (parser) — wiki data-quality issue, not a tool bug. The parser returns what the table contains; classification of blank/ambiguous "Skills available" cells into "any skill"/"combat only"/specific-skill is a downstream feature, not a fix. A higher-level `osrswiki.skill_lamps(skill)` helper that falls back to per-quest `Rewards` sections to classify ambiguous rows was considered and declined (2026-07-13).
- **Fixed:** 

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

### 2026-07-12 — bone XP table fetched from wrong wiki page

- **Tool:** osrs_math.banking._bury_xp_table / bone_xp_table / prayer_xp
- **Input:** `prayer_xp("Wyrmling bones", "chaos_temple", True)` returned `0.0`
- **Expected:** `175.0` (Wyrmling bones bury XP 25 × 7 effective at chaos temple)
- **Got:** `0.0` — the fetcher queried the `"Bones"` page, which is the
  single-item page for regular Bones, not a table of all remains. It has
  no bone-name/XP rows.
- **Workaround:** none needed after fix.
- **Status:** fixed
- **Fixed:** 2026-07-12 — `_bury_xp_table` now queries the `"Remains"` page
  across its "Bones" / "Untradeable bones" / "Demonic ashes" / "Shade
  remains" sections, finds the name column (header mentions bone/ash/remain
  /head, else column 2 to skip an icon column) and the "Base XP" / "XP" /
  "Experience" column. Falls back to `_FALLBACK_BONES` if the fetch fails.

### 2026-07-12 — coupon collector used two inconsistent probability models

- **Tool:** osrs_math.collection.coupon_collector_completion_chance /
  coupon_collector_weighted_completion_chance
- **Input:** `coupon_collector_completion_chance(6, 1/192, 5000)` returned
  `1.0` (and the weighted variant used an independent-product model).
- **Expected:** `~0.924` — P(complete) at 5000 trials, with the rate
  interpreted as "any-unique per trial, uniform among N" (matching
  `coupon_collector_expected`'s `(n/rate)*H_n` formula).
- **Got:** `1.0` — the uniform version used `(1 - k*rate)` (treating `rate`
  as a per-item rate), giving near-1.0 at high trials. The weighted version
  used `prod_i (1 - (1-r_i)^trials)` (independent items), which is a
  different model from the mutex/inclusion-exclusion one the `expected`
  formula assumes.
- **Workaround:** none needed after fix.
- **Status:** fixed
- **Fixed:** 2026-07-12 — uniform version now uses
  `sum_k (-1)^k C(n,k) (1 - k*rate/n)^trials`. Weighted version now uses
  inclusion-exclusion `sum_S (-1)^|S| (1 - sum_{i in S} r_i)^trials`
  (mutex: at most one item drops per trial). Both now agree with their
  `*_expected` counterparts. Doctests pinned to the corrected values.

### 2026-07-12 — GIMClient exposed no Achievement Diary data (LLM misdiagnosed as "unsupported")

- **Tool:** osrs_math.groupiron.GIMClient
- **Input:** An LLM (asked about diary completion) told the user
  "GIMClient does not support checking diary completion." It concluded this
  from the AGENTS.md `GIMClient` method table, which had no `diary()` entry.
- **Expected:** The live groupiron.men API ships a `diary_vars` array (62
  packed signed-int varp values) for every player, and the website renders
  per-region/per-tier completion + task lists from it. The data is fully
  present and decodable.
- **Got:** `GIMClient.fetch()` already copied `diary_vars` into its returned
  dict (line 161, `"diary_vars": player.get("diary_vars", [])`), but no
  public method surfaced or decoded it, no CLI subcommand existed, and the
  AGENTS.md table didn't document it. So the capability was present-but-
  unimplemented, not unsupported — the LLM's "not supportable" was wrong.
- **Workaround used to answer the user:** extracted the website's
  `parseDiaryData` JS from the inline bundle, verified the per-tier check
  arrays against `diary_data.json` task counts (all 48 tiers matched),
  and inspected the live API response to confirm the field exists.
- **Status:** fixed
- **Fixed:** 2026-07-12 — Added `_DIARY_TABLE` (verbatim port of the
  website's decoder; `bit`/`eq`/`or` check kinds, unsigned-32 masking to
  match JS `>>>`), `GIMClient._decode_diaries()` / `diary(query=None)`, a
  `python -m osrs_math diary [region]` subcommand, and an AGENTS.md row.
  Task labels fetched once from `https://groupiron.men/data/diary_data.json`
  and cached to `wiki_cache/diary_data.json`. 6 new tests (4 deterministic
  decoder tests + 2 live). Lesson: when a method is missing from the docs,
  check `fetch()`'s raw output and the website's client JS before declaring
  a feature "unsupported" — the API may already provide the data.


### 2026-07-18 — parse_rarity corrupts fractions with comma thousands separators

- **Tool:** osrswiki.extractors.parse_rarity (`_MULTI_ROLL_RE` / `_PLAIN_FRACTION_RE`, extractors.py:449-451)
- **Input:** `parse_rarity("2 × 1/1,024")` (Zulrah uniques), `parse_rarity("1/1,024")`
- **Expected:** `(2, "1/1,024", 0.0977)` / `(1, "1/1,024", 0.0977)`
- **Got:** `(2, "1/1", 100.0)` / `(1, "1/1,024", 100.0)` — `(\d+)` stops at the comma, so the denominator becomes 1 and the percent 100.0.
- **Impact:** CRITICAL data corruption in the flagship workflow: `wiki.drops("Zulrah", section="Uniques")` → `osrs_math.expected_kills_for_item(drops, "Tanzanite fang")` returns **1.0 kills** (should be ~512). Any drop with a comma'd denominator (all 1/1,024-class uniques, DT2 bosses, etc.) is affected; multi-roll entries also get a corrupted `per_roll_fraction` string.
- **Status:** open
- **Fixed:** 2026-07-18 — `_MULTI_ROLL_RE`/`_PLAIN_FRACTION_RE` now accept comma thousands (`(\d[\d,]*)`, stripped before computing); `per_roll_fraction` is emitted comma-free (canonical form). Same bug fixed in `osrs_math.drops.parse_fraction`. Tests: `test_multi_roll_comma_thousands`, `test_plain_fraction_comma_thousands`, `test_zulrah_fang_rate_not_corrupted`, `test_zulrah_expected_kills_downstream` (expected_kills 512, median 355).

### 2026-07-18 — redirects not followed; resolve→item pipeline breaks on aliases

- **Tool:** osrswiki.Wiki.wikitext/html/item/monster/bonuses/extract (all `action=parse`/`query` calls)
- **Input:** `wiki.item("D scim")`, `wiki.intro("DHL")`, `wiki.monster("Dag rex")`
- **Expected:** follow the redirect to the canonical page and return its data
- **Got:** `None` / `""` — none of the API calls pass `redirects=1`, so parse returns the `#REDIRECT [[...]]` wikitext (or an empty extract) instead of the target page.
- **Workaround:** `wiki.resolve()` first (it happens to canonicalize via search), but any direct lookup on an alias silently returns nothing.
- **Status:** open
- **Fixed:** 2026-07-18 — `redirects=1` on every parse/query call; `resolve()` canonicalizes via the redirect table; new `wiki.canonicalize(title)`. Tests: `TestRedirectsAndErrors`.

### 2026-07-18 — API error responses cached as data; missing pages fail silently

- **Tool:** osrswiki.client.ApiClient.get / Wiki.wikitext / Wiki.tables / Wiki.item
- **Input:** `wiki.wikitext("Zulrah", section=999)` (invalid section), `wiki.tables("Zzx not a page")`
- **Expected:** raise `WikiError`/`PageNotFound`; never cache error responses
- **Got:** `""` / `[]` — the API's `{"error": {...}}` JSON is written to the on-disk cache (1-year TTL) and every accessor silently returns empty. Transient errors become year-long poisoned cache entries.
- **Status:** open
- **Fixed:** 2026-07-18 — `ApiClient.get` raises `ApiError(code, info)` on `{"error": ...}` bodies (both the standard dict shape and Bucket's string shape) and never writes them to the cache; pre-poisoned cache entries raise on read. `missingtitle` maps to `PageNotFound`. Cache TTL reduced 1 year → 1 hour. Tests: `TestClient`.

### 2026-07-18 — members-flag "(m)" pollutes drop item names

- **Tool:** osrswiki.tables._TableParser (handle_data accumulates `<sub title="Members-only">(m)</sub>` text)
- **Input:** `wiki.drops("Guard")`
- **Expected:** item names "Iron bolts", "Blood rune"
- **Got:** 12/36 entries named "Iron bolts(m)", "Key (medium)(m)", "Clue scroll (medium)(m)" — breaks any downstream name join (bucket lookups, `osrs_math.banked_xp`). Note the `<sup>/<sub>` stripping in `tables._strip_html` is dead code (cell text is built from data nodes only, tags never enter `_cell_parts`), which is why the sub text leaks.
- **Status:** open
- **Fixed:** 2026-07-18 — the table parser now tracks `<sub>` depth and suppresses its data (members `(m)` / f2p `(f)` markers); `<sup>` citation text is kept. Tests: `TestSubSuppression`, `test_members_marker_stripped` (Guard live).

### 2026-07-18 — nested tables corrupt the enclosing table

- **Tool:** osrswiki.tables._TableParser (no depth tracking for `<table>` boundaries)
- **Input:** a table with a `<table>` inside a `<td>` (52 of ~512 cached pages contain the pattern: quest pages, diaries, Dragon scimitar, Achievement Diary, …)
- **Expected:** nested table content flattened into the cell, outer rows intact
- **Got:** the inner `</table>` pops the OUTER table off the stack — its rows after the nested one are lost, and the inner rows get merged into the outer table. Synthetic repro: 4-row outer table with one nested cell → 3 rows returned, row 4 missing.
- **Status:** open
- **Fixed:** 2026-07-18 — parser now tracks table depth (`_nest_depth`/`_skip_depth`); nested tables' structure is ignored and their text flattens into the enclosing cell. Tests: `TestNestedTables` (3 tests).

### 2026-07-18 — drop entries carry no provenance (section/version/activity)

- **Tool:** osrswiki.Wiki.drops / extractors.DropEntry
- **Input:** `wiki.drops("Guard")` (combat tables + pickpocketing tables), `wiki.drops("Abyssal demon")` (3 monster versions)
- **Expected:** each entry labeled with its source section/table/dropversion
- **Got:** a merged flat list — pickpocket loot ("Coins 30 Always") is indistinguishable from combat drops; 2 "Abyssal whip 1/512" entries from different versions can't be told apart. The `Table.section` info exists at parse time and is discarded.
- **Status:** open
- **Fixed:** 2026-07-18 — `DropEntry` gains `section`/`table_caption` (HTML path) and `version`/`drop_type`/`level`/`league_region`/`rare_drop_table` (bucket path). `drops()` is bucket-first with per-version rows and a `version=` filter; `drop_type` distinguishes pickpocket (`thieving`) from combat. Tests: `test_guard_drop_type_distinguishes_pickpocket`, `test_version_filter`, `test_html_section_path_still_works`.

### 2026-07-18 — named citations "[d 1]" never resolve

- **Tool:** osrswiki.tables.resolve_citations (regex `\[(\d+)\]`)
- **Input:** `wiki.drops("Guard")` — "Key (medium)" rarity is "Always[d 1]"
- **Expected:** named refs resolved like numeric ones
- **Got:** no `citations` key on the entry; the marker leaks into the rarity string instead.
- **Status:** open
- **Fixed:** 2026-07-18 — the parser now captures citation targets structurally from `<a href="#cite_note-N">` hrefs into `Cell.ref_ids`; `extract_drops_from_table` resolves them via `resolve_ref_ids` (numeric and named markers alike). Tests: `TestCitationCapture`.

### 2026-07-18 — wikitext drops fallback returns a different schema than the HTML path

- **Tool:** osrswiki.extractors.parse_drops_wikitext vs extract_drops_from_table
- **Input:** `parse_drops_wikitext(wiki.wikitext("Abyssal demon"))`
- **Expected:** same dict shape as HTML-path entries (rarity_fraction, rolls, per_roll_*, quantity_min/max, price, high_alch)
- **Got:** only `{name, quantity, rarity}` — downstream `osrs_math` functions (per_roll_probability, expected_gp) silently degrade to None on fallback data.
- **Status:** open
- **Fixed:** 2026-07-18 — `parse_drops_wikitext` now emits full DropEntry dicts (rarity_fraction extracted from raw rarity text, quantity parsed, `_enrich_drop_entry` applied). `"Always"` normalizes to `rarity_fraction="1/1"` on all paths.

### 2026-07-18 — extract() silently returns "" for table-only sections

- **Tool:** osrswiki.Wiki.extract
- **Input:** `wiki.extract("Zulrah", section="Weapons and armour")`
- **Expected:** a signal that the section exists but is table-only (e.g. "[table: 8 rows — use tables()]")
- **Got:** `""` — an LLM can't distinguish "empty section" from "section full of data in tables". explaintext omits all tables silently.
- **Status:** open
- **Fixed:** 2026-07-18 — `extract()` detects empty-body sections with tables and returns a pointer marker ("[Section X has no prose — N table(s), ~M rows. Use tables(...)]"). Tests: `TestExtractMarkers`.

### 2026-07-18 — quest requirement links misclassified as items

- **Tool:** osrswiki.extractors._parse_quest_requirements
- **Input:** `wiki.quest("Recipe for Disaster")`
- **Expected:** "Cook's Assistant" as a quest requirement
- **Got:** `{"type": "item", "name": "Cook's Assistant"}` — single-bullet `[[X]]` links are typed "item" even in the `requirements` param; also "Completion of the following quests:" leaks as a `text` requirement because the header detection only accepts non-bulleted lines. The parser is shared between `requirements` (should default links to quest) and `items` (default to item).
- **Status:** open
- **Fixed:** 2026-07-18 — `_parse_quest_requirements` is field-aware (`default_link_type="quest"` for requirements, `"item"` for items) and treats bulleted "Completion of the following..." lines as headers. Tests: `TestQuestFixes` (RfD Cook's Assistant is a quest; DS2 has no header leak).

### 2026-07-18 — Bucket API unexplored (structured data endpoint exists)

- **Tool:** osrswiki (whole library)
- **Input:** `api.php?action=bucket&query=bucket('dropsline').where('page_name','Abyssal demon').select(...).run()`
- **Expected:** the library to use the wiki's structured data store where possible
- **Got:** everything goes through HTML/wikitext parsing. Bucket exposes `dropsline` (every drop on the wiki, per version, with `rare_drop_table` flag — fixes the RDT blind spot in drop_sources), `infobox_item` (incl. `high_alchemy_value` — fixes ironman GP lookups without per-item page fetches), `infobox_monster`, etc. One HTTP call, no parsing. Schemas live in the `useBucket(...)` calls of the corresponding Lua modules (e.g. Module:Infobox Item, Module:DropsLine).
- **Status:** open (feature gap, not a bug)
- **Fixed:** 2026-07-18 — new `osrswiki/bucket.py`: `BucketQuery` builder (`.where/.select/.limit/.sub/.run`, `Or(...)` clauses, Lua string escaping, local schema validation against `BUCKET_SCHEMAS`) + `BucketClient`. `Wiki` gains `bucket_query`/`bucket_run`/`item_data`/`monster_data`; `drops()` and `drop_sources()` are bucket-first (drop_sources now includes RDT/Gem sources, `include_rdt=False` opt-out).

### 2026-07-18 — expected_kills_for_item ignored entry rolls by default

- **Tool:** osrs_math.drops.expected_kills_for_item / kills_for_confidence
- **Input:** `expected_kills_for_item(drops, "Tanzanite fang")` (rolls=2, per-roll 1/1024)
- **Expected:** ~512 kills
- **Got:** 1024 — `rolls_per_kill` defaulted to 1 and the `if rolls_per_kill else rolls_per_entry` fallback never fired (1 is truthy), unlike sibling functions which default to None.
- **Status:** fixed
- **Fixed:** 2026-07-18 — both functions now default `rolls_per_kill=None` (use each entry's own `rolls` field), matching `expected_per_kill`/`expected_over_kills`/`expected_gp`.

### 2026-07-18 — banking._bury_xp_table parsed 0 bones from the 'Remains' page (icon column + citation markers)

- **Tool:** osrs_math.banking.bone_xp_table (wiki table parsing)
- **Input:** `bone_xp_table()` → parses `wiki.tables("Remains", section=...)` for Bones / Untradeable bones / Demonic ashes / Shade remains.
- **Expected:** ~50+ `{bone_name: bury_xp}` entries from the live table.
- **Got:** `{}` — silently fell back to a hardcoded 22-bone table that was also STALE (Wyrmling bones 25 vs actual 21; "Sun-kissed bones: 25" was hallucinated — they aren't buried at all). Root causes: (1) the Remains tables lead with an icon column whose header DUPLICATES the name header (`['Bones', 'Bones', ...]`), so the first-keyword-match heuristic picked the empty icon column; (2) name cells carry citation markers (`'Superior dragon bones[f]'`) that broke exact joins; (3) libation-bowl bones (Sun-kissed, blessed shards) aren't in the Remains table at all — they live on the 'Blessed bone shards' page.
- **Workaround:** none needed after fix.
- **Status:** fixed
- **Fixed:** 2026-07-18 — name column now takes the LAST keyword match (skips the duplicate icon header); `_clean_name` strips `[...]` citations and normalizes first-letter case (link display text is lowercase on some pages); the fallback now emits a loud `UserWarning` and mirrors the live table values; added `libation_xp_table()` (+ `'libation'`/`'libation_sunfire'` methods in `bone_xp_table`) sourced from the 'Blessed bone shards' page, keyed by unblessed drop names so Lunar Chest loot (Sun-kissed bones, Blessed bone shards) joins correctly.
