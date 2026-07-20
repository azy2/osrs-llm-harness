# OSRS Project Instructions

## Core Rule: Never Trust Your Memory

**Never answer from memory.** Training data about OSRS is outdated and frequently wrong — Jagex patches the game constantly, drop rates get rebalanced, new content ships, and wiki pages are rewritten. Any factual claim — item stats, drop rates, quest requirements, mechanics, monster stats, XP rates — **must be verified against the live wiki** before you state it.

Your first step for *any* factual OSRS question is always a wiki query. If the wiki client returns nothing or the data is ambiguous, say so rather than guessing. Approximations are fine, but they must come from verified data fed into the math library — never from a number you "remember."

The one exception: the math itself (probability formulas, XP table, the Jagex interpolation, coupon collector). Those are engine code with tests and doctests pinning the values. Trust the library output.

---

## User Context: Ironman

The user is an **ironman** who is **experienced with the game**. They know the mechanics, the grinds, and the meta — you don't need to explain what a skill cape is or why Barrows matters. They prioritize efficiency.

### Ironman rules that shape every answer

1. **Never suggest, assume, or recommend buying anything from the Grand Exchange.** Ironmen cannot. This includes "just buy X on the GE," "the GE price is...", and any plan that assumes a purchase. If a guide or wiki page frames something as "buy for N gp," translate it to the ironman equivalent (craft it, mine it, kill for it, do the activity that drops it).

2. **Always discuss alternative / ironman-viable methods** where the GE shortcut is the default advice. When the wiki or common knowledge says "fastest way is to buy," you owe the user the gather-and-process path: where the materials come from, what the XP/action looks like, and what the real time cost is for someone who can't just spend gold.

3. **Account for untradeables and one-time gets.** Many BIS items for ironmen are untradeable (fire cape, fighter torso, dragon defender, void, etc.). The path to those is activity-based, not gold-based.

4. **Don't be patronizing about the game.** The user has played for years. Match their level — talk about tick mechanics, DPS, grind math, and efficiency tradeoffs directly. Don't over-explain basics.

5. **Ironman economics: GE `price` as a value proxy, `high_alch` as realizable GP.** GE price reflects rarity/utility and is a useful value proxy even for ironmen (a Bandos chestplate's ~22m GE price vs ~170k alch value tells you it's worth chasing). `osrs_math.expected_gp` defaults to `price_field='price'` and **falls back to `high_alch`** when `price` is absent (the bucket-backed `drops()` path carries `high_alch` on every row but no GE price), so the natural call `expected_gp(drops, kills=1000)` gives a sensible non-zero answer either way. Pass `price_field='high_alch'` only when you specifically want realizable alch value.

### What you still need to ask the user (the tools can't see it)

- **Intentions and goals** — "what are you working on?", "what's your next target?"
- **Preferences** — "AFK or active?", "do you enjoy this content?"
- **Constraints the tools can't see** — "do you have the herblore level for stamina pots?" (GIMClient shows skills, but quest/diary unlocks sometimes need asking)

Before asking about stats, inventory, bank, or quests, **check `GIMClient` first** — you already have live data (see below). Only ask the user when the data is genuinely missing or stale.

---

## The Session Flow

When an OSRS question arrives, follow this decision chain:

```
QUESTION ARRIVES
│
├─ Factual lookup? (item stats, drop table, quest reqs, monster stats, mechanics)
│  → from osrswiki import Wiki; wiki = Wiki()
│  → DISCOVER first: wiki.page_info(title) — see what's on the page
│  → Then extract/parse the specific section or infobox
│
├─ About the player's actual account? (stats, inventory, bank, quests, position)
│  → from osrs_math import GIMClient; c = GIMClient()
│  → c.skill("magic"), c.bank("ranarr"), c.quest("dragon slayer"), c.summary()
│  → NEVER ask "what are your stats?" — you already have them
│
├─ Math question? (drop-rate probability, expected kills, set completion, DPS, XP, yield)
│  → Wiki for the data, osrs_math for the calculation
│  → import osrs_math as m
│  → m.at_least_one(1000, 1/512), m.coupon_collector_expected(6, 1/192), etc.
│  → m.simulate(one_run_fn) for anything with nested tables or suppression
│
├─ Combat question? (DPS, max hit, accuracy, gear comparison, time-to-kill)
│  → from osrsdps import DpsClient — the wiki's DPS calculator, headless
│  → dps.dps(monster=..., equipment=..., prayers=..., skills=...)
│  → dps.from_gim(...) to use live account stats
│  → osrswiki for monster/quest context, osrs_math for downstream math (kills/hr etc.)
│
└─ "How do I train X?" question?
   → wiki.extract("Skill training", section="...") for members (e.g. "Agility training")
   → wiki.extract("Pay-to-play Skill training", section="...") for F2P/P2P skills
   → osrs_math: m.xp_for_level(level), m.plan(current, target, xp_per_hour)
```

---

## Wiki Tool (osrswiki)

```python
from osrswiki import Wiki
wiki = Wiki()
```

A clean, LLM-friendly client for the Old School RuneScape wiki. **All methods cache by default** (**1-hour TTL**, on disk in `wiki_cache/`). Pass `cached=False` to force a fresh network fetch. Purge with `wiki.api.clear_cache()`.

**Data-source strategy:** structured data (drops, drop sources, item/monster stats) comes from the wiki's **Bucket** data store first — one HTTP call, typed values, per-version rows, no HTML parsing. HTML/wikitext parsing remains for prose, sections, and arbitrary tables. **Redirects are followed** everywhere (`item("D scim")` works), **missing pages and API errors raise** (`PageNotFound`/`ApiError`) instead of returning empty results, and error responses are never cached.

### The Discovery Workflow (follow this every time — don't skip steps)

```
1. RESOLVE the page name
   wiki.resolve("dragon scimmy") → "Dragon scimitar"
   (resolve() is fuzzy and canonicalizes through redirects)

2. DISCOVER what's on the page
   info = wiki.page_info(title)
   → .sections (with .level/.children/.table_count), .infobox_templates,
     .intro, .categories, .is_disambiguation
   Always do this before extracting large pages. Sections are shown as a
   tree — a section with children (e.g. a boss's "Drops") has no direct
   content; ask for a child.

3. EXTRACT the relevant section (NEVER the full page on large articles)
   wiki.extract(title, section="Experience costs")
   wiki.intro(title)  # often has the key numbers
   (Table-only sections return a marker like "[Section X has no prose —
   1 table(s), ~8 rows. Use tables(...)]" — follow the pointer.)

4. PARSE structured data if needed
   wiki.drops(title)                      # bucket: whole page, per-version
   wiki.drops(title, section="...")       # HTML: one sub-table
   wiki.drop_sources(title)               # bucket: every source incl. RDT
   wiki.item_data(title)                  # bucket: typed item data + alch
   wiki.monster_data(title)               # bucket: typed monster stats
   wiki.tables(title, section="X")        # any HTML table
   wiki.item/bonuses/monster/quest(title) # wikitext infoboxes

5. FALL BACK only if above returns empty/wrong
   wiki.html(title, section="...")      # raw rendered HTML
   wiki.wikitext(title, section="...")  # raw wikitext (for {{DropsLine}}, Lua modules)
   wiki.subpages(title)                 # data may be on subpages
   wiki.bucket_query(name)/bucket_run(lua)  # raw Bucket escape hatch
```

### Every API method

| Method | Returns | Use for |
|--------|---------|----------|
| `wiki.search(query, limit=10)` | `[{title, pageid, snippet, wordcount, timestamp}]` | Exact-prefix discovery. |
| `wiki.resolve(query)` | canonical title `str` | Fuzzy match → best page name, canonicalized through redirects. |
| `wiki.canonicalize(title)` | canonical title `str` | Follow redirects/normalization for an exact title. |
| `wiki.page_info(title)` | `PageInfo` | **Discovery.** `.sections` (with `.level`, `.children`, `.table_count`), `.infobox_templates`, `.intro`, `.categories`, `.table_count`, `.is_disambiguation`. Two API calls. |
| `wiki.sections(title)` | `list[SectionInfo]` | List of `{index, name, anchor, level, table_count, children}`. Skips transcluded ("T-1") sections. |
| `wiki.section_index(title, name, occurrence=None)` | `int \| None` | Case-insensitive name → numeric index (substring fallback). Returns first match when duplicates exist; pass `occurrence=N` to pick one. |
| `wiki.section_indices(title, name)` | `list[int]` | **All** indices for a name (duplicate-section discovery, e.g. diary "Rewards"). |
| `wiki.intro(title)` | `str` | Lead section as plain text. Often has the key numbers. |
| `wiki.extract(title, section=None, occurrence=None)` | `str` | Clean plain text. **Table-only sections return a marker** pointing to `tables()`/`drops()` instead of a misleading empty string. |
| `wiki.html(title, section=None, occurrence=None)` | `str` | Fully rendered HTML. Raw fallback. |
| `wiki.wikitext(title, section=None, occurrence=None)` | `str` | Raw wikitext. For `{{DropsLine}}`, Lua modules (`Module:...`). |
| `wiki.tables(title, section=, occurrence=None, caption=, css_class=, drop_tables_only=, include_navboxes=)` | `list[Table]` | Parsed content tables. Navbox/messagebox/infobox tables skipped by default. |
| `wiki.infobox(title, template="Infobox Item")` | `dict \| None` | One specific infobox. `None` if absent. |
| `wiki.infoboxes(title)` | `{template_name: dict}` | **Auto-detects ALL infoboxes.** Use this when you don't know the template name (multi-word ones like "Infobox Combat Achievement" break manual lookup). |
| `wiki.quest(title)` | `dict \| None` | Requirements (skill/quest/item/text) + rewards (xp/item/qp/text) + difficulty/length/series. |
| `wiki.monster(title)` | `dict \| None` | `Infobox Monster`: name, combat, hitpoints, att/def/str, slaylvl, slayxp, `versions` list. |
| `wiki.item(title)` | `dict \| None` | `Infobox Item`: name, value, weight, members, equipable, id. **No crafting/skill reqs here** — those are in prose. |
| `wiki.bonuses(title)` | `dict \| None` | `Infobox Bonuses`: equipment combat stats + slot + speed. |
| `wiki.drops(title, section=None, version=None)` | `list[dict]` | **Drop table entries.** Bucket-backed (whole page, per-version, alch on every row) when `section` is omitted; HTML table parse (with GE `price`) for a specific section. See fields below. |
| `wiki.drop_sources(title, include_rdt=True)` | `list[dict]` | Item → everywhere it drops. **Bucket-backed: includes RDT/Gem-table sources** (labeled `via_rare_drop_table`; pass `include_rdt=False` for direct only). Falls back to the page's rendered table (direct only) if bucket has nothing. |
| `wiki.item_data(title)` | `list[dict]` | **Bucket `infobox_item`**: typed `item_id`, `high_alchemy_value`, `value`, `weight`, `tradeable`, `buy_limit`, `quest`, `league_region` — one row per version. |
| `wiki.monster_data(title)` | `list[dict]` | **Bucket `infobox_monster`**: typed `combat_level`, `hitpoints`, `slayer_level`, `slayer_experience`, att/def/str/mage/range, `max_hit`, `attack_speed`, `attribute`, `slayer_category` — one row per version. |
| `wiki.bucket_query(bucket_name)` | `BucketQuery` | **Raw Bucket builder.** `.where(field, val)` / `.where(field, op, val)` / `.where(Or((f,v),(f,v)))` / `.select(...)` / `.limit(n)` / `.run()`. Field names validated against `BUCKET_SCHEMAS`. |
| `wiki.bucket_run(lua_query)` | `list[dict]` | Raw Bucket Lua escape hatch — must end in `.run()`. |
| `wiki.subpages(title)` | `list[str]` | Subpage titles. **`page_info()` won't tell you about subpages** — use this when data may be split. |
| `wiki.category_members(category, limit=100)` | `list[str]` | Pages in a category ("Monsters", "Money making guides"). `Category:` prefix optional. |
| `wiki.backlinks(title, limit=100)` | `list[str]` | Pages linking to a title ("what points here?"). |
| `wiki.embedded_in(template, limit=100)` | `list[str]` | Pages transcluding a template ("every page with Infobox Monster"). |

### `wiki.drops()` entry fields (the structured drop entry)

Each dict from `wiki.drops()` carries **only the fields that are present** (check with `.get()`). The fields:

| Field | Type | Notes |
|-------|------|-------|
| `name` | str | Always present. Members markers are stripped (`"Iron bolts"`, never `"Iron bolts(m)"`). |
| `quantity` | str | Always present (raw, e.g. `"42–54 (noted)"`). |
| `rarity` | str | Always present (display, e.g. `"1/512 [1]"`, `"2 × 1/1,024"`, `"Always"`). |
| `rarity_fraction` | str | **Canonical, comma-free** — `"1/512"`, `"1/1024"`. `"Always"` normalizes to `"1/1"`. |
| `rarity_percent` | str | If present (HTML path only). |
| `rolls` | int | Rolls per kill (multi-roll bosses: Zulrah 2, Moons, Grotesque Guardians). |
| `per_roll_fraction` | str | Canonical per-roll rate, e.g. `"1/1024"` (comma-safe). |
| `per_roll_percent` | float | Per-roll rate as a percentage (4-decimal precision). |
| `quantity_min` / `quantity_max` | int | Parsed quantity range. |
| `quantity_noted` | bool | True if noted. |
| `price` | str | GE price — **HTML section path only** (bucket has no GE data). Informational for ironmen. |
| `high_alch` | str | Alch value — the realizable value for an ironman. **Present on every bucket-path row.** |
| `notes` | str | If present (incl. `(f)` free-to-play markers, alt-rarity notes). |
| `citations` | list[str] | Resolved citation markers (numeric `[1]` and named `[d 1]` both resolve). HTML path. |
| **Provenance** | | |
| `version` | str | Monster version, e.g. `"Standard"`, `"Wilderness Slayer Cave"` (bucket path). Filter with `drops(title, version="...")`. |
| `drop_type` | str | Activity type: `"combat"`, `"thieving"`, `"reward"`, … (bucket path). Distinguishes pickpocket loot from combat drops. |
| `league_region` | str | League region(s) (bucket path). |
| `level` | str | Drop source level (bucket path). |
| `section` / `table_caption` | str | Source section/table on the page (HTML path). |
| `rare_drop_table` | bool | Bucket's RDT flag (sparsely populated by the wiki — most RDT-via drops are NOT flagged). |

### `wiki.drop_sources()` entry fields

`{source, version, level, quantity, rarity, rarity_fraction, league_region, drop_type, via_rare_drop_table}` — one row per DropsLine on the wiki for that item, direct sources first. This is **complete coverage**: items on the Rare/Gem Drop Table appear (hundreds of rows for RDT items), unlike the item page's rendered `{{Drop sources}}` table.

### The Bucket layer (raw structured access)

The wiki stores its structured data (drop lines, item/monster infoboxes) in queryable **buckets** — `wiki.item_data`/`monster_data`/`drops`/`drop_sources` are conveniences over it. For anything custom:

```python
from osrswiki import Or

rows = (wiki.bucket_query("dropsline")
          .where("item_name", "Abyssal whip")
          .where(Or(("page_name", "Abyssal demon"), ("page_name", "Unsired")))
          .select("page_name", "page_name_sub", "drop_json")
          .limit(50)
          .run())
```

- Buckets: `dropsline` (every drop line; fields `item_name`, `rare_drop_table`, `drop_json` — `drop_json` is a JSON string with `Dropped item`, `Drop Quantity`, `Quantity Low/High`, `Rarity`, `Rolls`, `Drop Value` = per-unit **high alch**, `Drop type`, `Drop level`, `League region`, notes), `infobox_item`, `infobox_monster` (field names in `osrswiki.BUCKET_SCHEMAS`; `.select()` validates against them locally).
- Every row also has `page_name`, `page_name_sub` (`"Page#Version"` for versioned pages), `subversion`.
- `.select()` is **required** (API rejects empty selects). Values come back typed (numbers, bools, lists).
- `wiki.bucket_run("bucket('dropsline').where(...).select(...).run()")` for a raw string. Forget `.run()` and you get the query plan echoed back (raises with a hint).

### `Table` object (from `wiki.tables()`)

Attributes: `.rows`, `.headers`, `.data_rows`, `.caption`, `.section`, `.css_class`, `.is_drop_table`, `.is_navbox`. Methods: `.to_dicts()` → `list[dict]` (**full untruncated cell text** — use this when you need complete cell values), `.to_markdown(max_col_width=120)` → compact str (long cells truncated with `…`; pass `max_col_width=None` to disable). Filter with `filter_tables(tables, section=, caption=, css_class=, drop_tables_only=)` — **never hardcode numeric indices** (editors reorder tables).

---

## Math Tool (osrs_math)

```python
import osrs_math as m
```

The repeated mathematical patterns of OSRS. Pure engine — it never fetches data (with two documented exceptions in `banking`). Data comes from `osrswiki` or the caller; the library does the math. Uses `scipy`/`numpy` when available (this project's `flake.nix` provides them via `nix develop`/direnv), pure-`math` fallback otherwise.

Submodules: `probability`, `drops`, `collection`, `xp`, `ticks`, `jagex_interp`, `banking`, `groupiron`. The top-level package re-exports everything, so `m.coupon_collector_expected(...)` works directly.

### `GIMClient` — live player data (check this FIRST, after wiki)

```python
from osrs_math import GIMClient
c = GIMClient()  # credentials resolve from the OS credential store / env
```

Live OSRS account data via the groupiron.men API. **Always check this before asking the user about stats, bank, or quests — you already have it.** Static lookups (item IDs → names, quest indices → names) load from `wiki_cache/items.json`, `wiki_cache/quests.json`, `wiki_cache/quest_order.txt`. The account fetch itself is **never cached** — every call is fresh.

**Credentials**: group name, API token, and player RSN live in the **OS credential store** (Windows Credential Manager / Linux Secret Service — see `osrs_math/credstore.py`). Resolution per field: `GIMClient(group=..., token=..., player=...)` args → `GIM_GROUP` / `GIM_TOKEN` / `GIM_PLAYER` env vars → the store (env vars are the headless/CI fallback — never a file). Onboarding a new user: **do not collect the token yourself — it must never enter your context.** Run `python setup.py` (project root — safe for agents): it opens the interactive onboarding in a **new terminal window** on the user's desktop, where they enter group/token/RSN directly (token hidden); it stores everything and live-verifies. Don't run `scripts/gim_onboard.py` from your own shell — it refuses without an interactive stdin. See **SETUP.md** step 3.

**The bank only updates when the player opens their bank in-game.** If a search returns nothing or looks stale, mention it.

| Method | Returns | Example output |
|--------|---------|-----------------|
| `c.fetch()` | structured `dict` | Raw: username, skills, inventory, equipment, bank, rune_pouch, seed_vault, quests, stats, position, last_updated. |
| `c.skill(name=None)` | str | `"Magic: Level 80 (2,180,641 XP)"`. No arg = all 23 skills. Fuzzy + aliases (`"hp"`→Hitpoints, `"str"`→Strength, `"craft"`→Crafting, …). |
| `c.inventory(query=None)` | str | Items in inventory, optionally filtered. |
| `c.equipment(query=None)` | str | Worn items. |
| `c.bank(query=None)` | str | **Merged: bank + inventory + rune pouch + equipment.** Always use this for item searches — finds things wherever they are. |
| `c.bank_find(query)` | str | Alias for `bank(query)`. |
| `c.seed_vault(query=None)` | str | Seed vault contents. |
| `c.rune_pouch()` | str | Rune pouch contents. |
| `c.quest(query=None)` | str | No arg: `"Quests: 143/210 completed, 5 started, 62 not started"`. With arg: fuzzy-matches all quests containing the query words; status is `completed` / `started` / `not started`. |
| `c.position()` | str | `"Position: (x, y, plane N) — Area name"` (area guessed from coords). |
| `c.diary(query=None)` | str | Achievement Diary completion. No arg: per-region tier summary (`"Diaries: 3/12 regions complete, 9/48 tiers complete"` + `✓E ✓M ✓H ✗El` per region). With a region name (fuzzy: `"kand"`, `"kourend"`, `"lum"`): per-tier counts and the incomplete tasks listed by name. Decoded from `diary_vars` via the same bit/value table the groupiron.men site uses; task labels cached in `wiki_cache/diary_data.json` (fetched once on first use). |
| `c.stats()` | str | HP, prayer, energy, world, position. |
| `c.total_level()` | str | `"Total level: N"`. |
| `c.summary()` | str | Full multi-line account snapshot (skills sorted, inv, equip, bank count, last updated). |
| `c.item_name(item_id)` | str | ID → name. |
| `c.quest_name(idx)` | str | API array index → quest name (uses RuneLite enum ordinal order from `quest_order.txt`). |

**Quest status codes:** `0`=started, `1`=not started, `2`=completed.

**Proper order:** Wiki the factual content → `GIMClient` to ground it in the user's actual account (do they have the level? the item? the quest done? the diary tier?) → `osrs_math` for the calculation. For diary requirements (e.g. Kandarin diary magic secateurs bonus, the flat +10/13/17/25 in `jagex_interp`), check `c.diary("kandarin")` to see which tiers are complete before applying the bonus.

### `probability` — stats primitives + simulation

```python
m.at_least_one(1000, 1/512)            # P(≥1 in 1000 kills) → 0.858
m.expected_trials(1/512)              # mean kills for 1 → 512
m.median_trials(1/512)                # median → 355
m.trials_for_confidence(1/512, 0.95)  # 95% confident → 1533
m.dry_streak_prob(2000, 1/512)        # P(going 2000 dry) → 0.020
m.unlucky_percentile(2000, 1/512)    # percentile (0-100) → 2.0

m.binomial_pmf(k, n, p) / binomial_cdf(k,n,p) / binomial_sf(k,n,p)  # survival fn = P(≥k+1)
m.binomial_quantile(n, p, q)          # smallest k with P(X≤k) ≥ q; honest drop-count percentile bands
m.negative_binomial_mean(r, p)        # r/p
m.negative_binomial_cdf(k, r, p)      # P(r-th success by trial k)
m.negative_binomial_quantile(r, p, q) # smallest k with P(r-th success by trial k) ≥ q
m.hypergeometric_pmf(k, n, K, N)      # draws without replacement (clue rewards, batch loot)
m.hypergeometric_cdf(k, n, K, N) / hypergeometric_sf(k, n, K, N)  # ≤k / ≥k+1

m.variance_trials(p) / m.stdev_trials(p)  # geometric spread — drop grinds have huge variance

# Simulation harness (for nested tables, suppression, dup protection, anything intractable)
def one_run():
    # your boss-specific mechanics here
    return metric  # kills, xp, gp — whatever you're measuring

res = m.simulate(one_run, iterations=10000, seed=42)
# res.mean, res.stdev, res.percentile_5/25/50/75/95, res.min, res.max, res.raw
# res.ci(0.95) → (lower, upper) CI for the mean
# res.summary() → "mean=1234 (±std), 5th-95th: 990-1490, n=50000"
# seed= is reproducible AND side-effect-free (caller's RNG state is restored)
m.simulate_distribution(one_run, iterations=10000, bins=20)  # binned histogram
m.percentile(samples, q)              # q-th percentile (0-100); raises on empty input
```

### `drops` — drop-rate math on `wiki.drops()` output

```python
drops = wiki.drops("Abyssal demon", section="Weapons and armour")

m.per_roll_probability(entry)         # float 0-1, from per_roll_fraction or rarity_fraction
m.rolls_per_entry(entry)             # parsed 'rolls' field, default 1
m.avg_quantity(entry)                # (min+max)/2, degrades to parsing quantity string
m.quantity_range(entry)              # (min, max)
m.parse_fraction("6 × 5/30")         # → (5, 30)

m.expected_per_kill(drops)            # [{name, expected_qty, p_at_least_one}]
m.expected_over_kills(drops, kills=1000)
# → [{name, expected_qty, p_at_least_one, expected_range}]
#   expected_range = (5th, 95th) percentile of total quantity (Binomial over kills×rolls)
m.expected_kills_for_item(drops, "Abyssal whip")        # → 512
m.kills_for_confidence(drops, "Abyssal whip", 0.5)      # median kills → 355
m.expected_gp(drops, kills=1000)  # GE price (value proxy) with high_alch fallback
# → {'total_gp', 'per_kill', 'by_item'}
m.drop_summary(drops, kills=1000)    # human-readable table + total expected GP
m.simulate_kills(drops, kills=100, iterations=10000, seed=None)
# → {item_name: SimulationResult} — Monte Carlo distribution per item (numpy-vectorized)

# Drops → collection bridge (per-kill probabilities, independent model)
m.per_kill_probabilities(drops, item_names=None)   # {name: p_kill} = 1-(1-p_roll)^rolls
m.any_drop_probability(drops, kills=1, item_names=None)  # P(≥1 of ANY listed item)
m.uniques_expected_kills(drops, item_names=None)         # E[kills] to collect ALL listed
m.uniques_completion_chance(drops, kills, item_names=None)   # P(all by N kills)
m.uniques_kills_for_confidence(drops, 0.5, item_names=None)  # median kills for the set
```

All of these default `rolls_per_kill=None` — each entry's own `rolls` field is used, so multi-roll bosses work automatically (`expected_kills_for_item(drops, "Tanzanite fang")` → 512, not 1024).

### `collection` — coupon collector, set completion, duplicates

**⚠️ Rate semantics — the #1 way to get a factor-of-N wrong answer.** The three models:

1. **Uniform** (`coupon_collector_*`): `any_unique_rate` = per-trial chance of getting *a* unique AT ALL (then uniform among the set). Per-item rate = `any_unique_rate / n`.
2. **Weighted** (`coupon_collector_weighted_*`): `rates[i]` = per-trial rate of item `i`, mutually exclusive per trial (requires `sum(rates) ≤ 1`, raises otherwise).
   The two agree when `any_unique_rate == n * per_item_rate`: `coupon_collector_expected(6, 6/192) == coupon_collector_weighted_expected([1/192]*6)`.
3. **Independent** (`independent_*`): each item drops independently per trial — the right model for **per-kill probabilities from a drop table** (a kill can drop several uniques). Build inputs with `m.per_kill_probabilities(drops)` or just use the `uniques_*` bridge functions directly on drop entries.

```python
# Uniform (all uniques same rate) — rate = chance of ANY unique per trial
m.coupon_collector_expected(6, 1/192)              # 6 uniques, any-unique rate 1/192 → 2822
m.coupon_collector_completion_chance(6, 1/192, 5000)  # P(complete) at N trials
m.coupon_collector_quantile(6, 1/192, 0.5)        # median trials
m.coupon_collector_distribution(6, 1/192)         # full CDF {trials: P}
m.coupon_collector_expected_duplicates(6, 1/192, at_trials=None)

# Weighted (per-item rates, mutex per trial) — inclusion-exclusion
m.coupon_collector_weighted_expected([1/192]*6)   # = coupon_collector_expected(6, 6/192)
m.coupon_collector_weighted_completion_chance(rates, trials)
m.coupon_collector_weighted_quantile(rates, q=0.5)

# Independent (per-kill probabilities from a drop table)
m.independent_completion_chance([1/500]*4, 1000) # prod(1-(1-p)^t) — exact
m.independent_any_chance([1/500]*4)              # P(≥1 of the items this trial)
m.independent_expected_trials([1/500]*4)         # → 1041 (≈ H_4/p)
m.independent_trials_quantile([1/500]*4, 0.5)    # → 919

# "Get K of one item" (negative binomial — NOT coupon collector)
m.expected_trials_for_item(2, 1/750)             # 2 Pharaoh's sceptres → 1500
m.chance_of_count(2, 1500, 1/750, at_least=True)  # P(≥2 in 1500)
m.kills_for_count_confidence(2, 1/750, 0.5)       # median kills for 2

# Duplicate protection (Moons model — EXACT NegativeBinomial, no simulation/seeds)
m.with_dup_protection_expected(12, 1/56)              # exactly 12/ (1/56) = 672
m.with_dup_protection_completion_chance(12, 1/56, trials)  # = P(Bin(trials, rate) ≥ 12)
m.with_dup_protection_quantile(12, 1/56, q=0.95)      # → 1017

# Compare (both sides exact → deterministic)
m.compare_protection_models(12, 1/56)
# → {'no_protection', 'with_protection', 'savings', 'savings_pct', 'summary'}

# Set-vs-item ("body OR legs")
m.expected_kills_for_any(item_rates)        # 1 / sum(rates) — mutex model
m.expected_kills_for_all(item_rates)         # = weighted coupon collector
m.expected_kills_for_subset(item_rates, target_indices)
```

**Don't conflate** "get K of one item" (negative binomial) with "collect a set" (coupon collector) — they're different problems with different functions.

### `xp` — XP & level math (universal table)

```python
m.xp_for_level(85)          # → 3,258,594
m.level_for_xp(5_000_000)  # → 89
m.xp_for_virtual_level(120)  # → 104,273,167 (beyond 99)
m.virtual_level_for_xp(104_273_167)  # → 120
m.xp_between(72, 85)        # → 2,359,337 (direction-agnostic)
m.xp_remaining(5_000_000, 99)

m.actions_to_level(cur_xp, target_xp, xp_per_action)
m.hours_to_level(cur_xp, target_xp, xp_per_hour)
m.time_to_level(cur_xp, target_level, xp_per_hour)  # → {hours, minutes, seconds}
# pass xp_per_action= to also get 'actions' (an action count needs it; XP/hr alone is not enough)
m.xp_progress(xp, target_level)  # → {current_level, xp_into_level, percent_into_level, ...}
m.xp_table(start=1, end=99, xp_per_action=None)  # → list of rows

m.plan(current_level, target_level, xp_per_hour, hours_per_day=None, xp_per_action=None)
# → {current/target level+xp, xp_needed, hours, days, summary}
m.planning_summary(current_xp, target_level, xp_per_hour, action_name="actions")

m.format_xp(13034431)     # "13,034,431"
m.format_hours(0.25)      # "15m"
# Constants: MAX_LEVEL=99, XP_CAP=200_000_000, LEVEL_99_XP=13_034_431, LEVEL_92_XP=6_517_253
```

### `jagex_interp` — the 256-fraction interpolation (farming/yield/success)

Jagex uses the *same* linear interpolation for every chance-based skill mechanic. The formula:

```
raw = floor((low*(99-level) + high*(level-1)) / 98)
chance = raw / 256
```

The CTS constants (`low`, `high`) are game data — look them up from the wiki Lua module (`wiki.wikitext("Module:Herb Farming calculator")`, etc.) and pass them in. **The formula is the repeated part; the constants are the one-off lookup.**

```python
m.raw_interp(39, 80, 99)           # → 80 (the raw numerator)
m.interp_chance(39, 80, 99)        # → 0.3125 (bare, no modifiers)

m.chance_to_save(low, high, level,
                 item_bonus=0.0,         # magic secateurs +0.1
                 flat_bonus=0,           # Kandarin diary +10/13/17/25
                 multiplicative_bonus=0.0)  # Attas plant +0.05
# Modifier order: item (mult, floored) → flat (add) → mult (floored) → interpolate

m.yield_from_lives(low, high, level, lives, ...)  # lives / (1 - save)
# lives: 3 (no compost) ... 6 (ultracompost)
# e.g. m.yield_from_lives(150, 210, 99, lives=5) → 27.8 (giant seaweed, supercompost)

m.expected_actions_until_failure(save_chance, starting_lives)
```

### `ticks` — the 0.6-second game clock

Everything in OSRS runs on the game tick. Converting between ticks, actions, and wall-clock time is one of the most repeated calculations in the game.

```python
m.TICK_SECONDS                  # 0.6
m.TICKS_PER_HOUR                # 6000
m.ticks_to_seconds(100)         # → 60.0
m.seconds_to_ticks(60)          # → 100.0
m.ticks_to_minutes / ticks_to_hours
m.actions_per_hour(3)           # 3-tick action → 2000.0
m.per_hour(87.5, 3)             # 87.5 XP per 3-tick action → 175,000 XP/hr
m.time_for_actions(2000, 3)     # seconds for 2000 3-tick actions → 3600.0
```

### `banking` — joining drops to XP tables

The "banked XP" pattern: join drop entries to an XP-per-unit table, multiply, sum.

```python
# Pure join (no I/O) — testable
m.banked_xp(items, xp_table, default=0.0)
# items: osrswiki.drops() output OR [{name, qty}]
# xp_table: {item_name: xp_per_unit}
# → {'total_xp', 'level_reached', 'by_item': {name: {qty, xp}}, 'unmatched': [names]}

# Over N kills (uses expected_over_kills internally)
m.banked_xp_from_drops(drops_entries, xp_table, kills=320, rolls_per_kill=6)

# Monte Carlo distribution (when you need the range, e.g. Moons completion)
# Shares simulate_kills' sampler and banked_xp's case-insensitive join.
m.banked_xp_simulated(drops_entries, xp_table, kills=320, rolls_per_kill=6,
                       iterations=10000, seed=None)
# → {total_xp_mean, total_xp_stdev, percentile_5/25/50/75/95, level_reached, unmatched, raw}
```

**Convenience fetchers** (these import `osrswiki` internally — the only I/O in the library; documented dependency. Cached by osrswiki so effectively free.):

```python
m.bone_xp_table(method="bury", chaos_altar_save=False)  # {bone_name: xp_per_unit}
# methods: 'bury', 'gilded_altar' (3.5x), 'ectofuntus' (4x), 'chaos_temple' (3.5x + 50% save),
#          'libation' (5 XP/shard), 'libation_sunfire' (6 XP/shard)
# On wiki-fetch failure: falls back to a small hardcoded table WITH a loud UserWarning —
# distrust the results when you see it (bones missing from the fallback score 0 XP).
m.prayer_xp("Dragon bones", "chaos_temple", chaos_altar_save=True)  # → 504.0
m.offering_methods()  # [{method, mult, bone_save, effective_mult}]

# Varlamore libation bowl (bless → chisel → sacrifice shards; doesn't fit the
# multiplier model, hence its own fetcher). Keys are UNBLESSED drop names and
# loose shards, so it joins drop tables directly:
m.libation_xp_table(sunfire=False)  # {'Dragon bones': 290.0, 'Sun-kissed bones': 225.0,
                                  #  'Blessed bone shards': 5.0, ...}
```

### CLI — `python -m osrs_math <command>`

```bash
# Probability
python -m osrs_math chance 1/512 1000        # P(≥1 in 1000 kills)
python -m osrs_math kills 1/512              # expected/median/95%/99%
python -m osrs_math kills 1/512 --median    # just the median
python -m osrs_math kills 1/512 --conf 0.95
python -m osrs_math dry 1/512 2000          # dry-streak odds + unlucky percentile
python -m osrs_math count 2 1/750 1500       # P(≥2 in 1500 games)

# Sets / coupon collector
python -m osrs_math set 6 1/192            # Barrows full set (expected/median/95%)
python -m osrs_math set 6 1/192 --median
python -m osrs_math set 6 1/192 --conf 0.95
python -m osrs_math set 12 1/56 --dup-protection   # Moons
python -m osrs_math set-compare 12 1/56   # how much dup protection helps

# XP / level
python -m osrs_math xp 85                   # XP for level 85
python -m osrs_math level 5000000           # level at 5M XP
python -m osrs_math to 72 85                # XP between levels
python -m osrs_math time 72 85 50000        # hours at 50k XP/hr
python -m osrs_math progress 5000000 99     # progress report

# Farming interpolation
python -m osrs_math yield 150 210 99 --lives 5
python -m osrs_math yield 39 80 99 --lives 6 --secateurs --kandarin hard

# Drops (fetches from osrswiki, cached)
python -m osrs_math drops "Abyssal demon" -s "Weapons and armour" --kills 1000
python -m osrs_math drops "Abyssal demon" --kills 1000 --high-alch   # alch value instead of GE

# Banking (fetches from osrswiki, cached)
python -m osrs_math banked-prayer "Lunar Chest" -s "Standard loot" \
    --kills 320 --method chaos_temple --save
python -m osrs_math banked-prayer "Lunar Chest" -s "Standard loot" \
    --kills 320 --method libation_sunfire   # Varlamore shard prayer (incl. Sun-kissed + shards)
# (--rolls defaults to each entry's own rolls field; pass it only to override)

# Rates accept thousands separators: `python -m osrs_math kills 1/1,024` works.

# Achievement Diary (live GIMClient)
python -m osrs_math diary              # all 12 regions: tier completion summary
python -m osrs_math diary lum          # Lumbridge & Draynor: per-tier + incomplete tasks
python -m osrs_math diary kourend      # fuzzy region match
```

---

## DPS Tool (osrsdps)

```python
from osrsdps import DpsClient
dps = DpsClient()   # spawns the Node sidecar lazily; keep one client per session
```

Headless interface to the **OSRS Wiki DPS calculator** ([weirdgloop/osrs-dps-calc](https://github.com/weirdgloop/osrs-dps-calc)) — the same engine behind the wiki's web calc, running locally via a bundled Node sidecar (`dps_calc/sidecar.bundle.mjs`, JSON-lines over stdio). Full-fidelity: special attacks, slayer helm, demonbane, raid scaling, weakness, powered staves, hit/TTK distributions, NPC→player damage.

**Calc rev is pinned** (`32815ff6`); game data (equipment/monsters/spells JSON) is vendored with it.

### Quick reference

```python
# The workhorse: one loadout, named everything
r = dps.dps(
    "Abyssal demon",                    # monster name or 'Name#Version' or {'name','version','inputs'}
    skills={"atk": 80, "str": 82},      # partial; unspecified = 99
    prayers=["piety"],                  # names, case-insensitive
    potions=["super combat"],           # per-stat max with each other and `boosts`
    equipment={"weapon": "Abyssal whip", "body": "Fighter torso"},
    buffs={"onSlayerTask": True},        # see PlayerSpec below
)
# → {'maxHit': 35, 'accuracy': 0.693, 'dps': 5.06, 'ttkSeconds': 31.9,
#    'expectedHit', 'maxAttackRoll', 'npcDefRoll', 'attackSpeedTicks',
#    'userIssues': [...], 'spec': {...if the weapon has a spec}}
print(DpsClient.summary(r))  # one-liner

# Live account stats + currently worn gear (exact item IDs)
r = dps.from_gim("Vorkath", prayers=["piety"])
# An explicit equipment mapping uses an otherwise-empty loadout; overlay worn
# gear instead with use_equipped=True.
r = dps.from_gim("Vorkath", equipment={"weapon": "Abyssal whip"}, use_equipped=True)

# Gear comparison: multiple loadouts in one call
resp = dps.calc([loadout_a, loadout_b], monster={"name": "Abyssal demon"})

# Other request types
r = dps.reverse(loadout, {"name": "Abyssal demon"})   # incoming damage
r = dps.ttk(loadout, {"name": "Abyssal demon"})       # P(kill time = t) dist, seconds
r = dps.compare("player_strength_level", "player_dps", loadout, {"name": "..."})  # sweeps
dps.lookup_equipment("whip")                           # ranked search + exact IDs/versions
# Resolve/correct names and infer slots without calculating:
dps.resolve_equipment(["Amulet of glory (3)", "Mixed hide legs"])
dps.lookup_monster("vorkath")

# Full power passthrough (any sidecar request)
dps.raw({"type": "calc", "loadouts": [...], "monster": {...},
         "include": {"details": True, "hitDist": True}})
```

### PlayerSpec (all fields optional)

| Field | Type | Notes |
|-------|------|-------|
| `skills` | `{atk, def, hp, magic, prayer, ranged, str, mining, herblore}` | default 99 |
| `boosts` | same keys | raw level deltas (default 0); combined with potions as per-stat max |
| `potions` | `['super combat', 'ranging potion', ...]` | display names or enum names |
| `prayers` | `['piety', 'rigour', 'burst of strength', ...]` | case-insensitive |
| `spell` | `'fire surge'` etc. | required for powered staves / manual casting |
| `equipment` | slot mapping **or list** of names/IDs | Mapping values: name, numeric ID, or `{name?, id?, version?}`. Lists infer slots. Canonical slots: `head cape neck ammo weapon body shield legs hands feet ring`; human aliases include `amulet→neck`, `torso→body`, `chaps→legs`, `boots→feet`, `gloves→hands`. |
| `style` | `'lash'`, `'rapid'`, ... | standard bows/crossbows/thrown weapons default to **Rapid**; other categories use their first style |
| `buffs` | `{onSlayerTask, inWilderness, kandarinDiary, chargeSpell, markOfDarknessSpell, forinthrySurge, soulreaperStacks, baAttackerLevel, chinchompaDistance, usingSunfireRunes}` | **all default false/0** (unlike the website, which defaults onSlayerTask=true) |
| `attackSpeed` | ticks | default: computed from weapon |

### MonsterSpec

`{'name': 'Abyssal demon'}` (+ optional `'version'`) or `{'id': 415}`. Ambiguous names default to the `'Standard'` version. Optional `inputs`: `monsterCurrentHp` (defaults to max HP — set it for partial-HP calcs like Ruby bolt procs), `defenceReductions` (`{dwh, bgs, arclight, elderMaul, vulnerability, accursed}`), raid scaling (`toaInvocationLevel`, `isFromCoxCm`, `partySize`, ...).

### Conventions & gotchas

- **Gear discovery/resolution is forgiving and inspectable.** Function-equivalent versions auto-resolve using the calc's alias families (`Amulet of glory` charges, `Black mask (i)` charges); usable states win over inactive/broken states. Full display names such as `Amulet of glory (3)` work directly. Slot-constrained fuzzy correction handles terminology like `{"chaps": "Mixed hide chaps"}` → Mixed hide legs. Use `resolve_equipment()` as a preflight; every calc result also includes `resolvedEquipment` and `combatStyle`.
- **Prefer IDs when available.** `lookup_equipment()` returns a ready-to-use `input: {id: ...}`. `from_gim()` uses exact worn IDs by default (falling back to the GIM item name only when the pinned calc dataset lacks that ID). Set `use_equipped=False` for no worn gear.
- **Ranged defaults to Rapid.** Standard bows, crossbows, and thrown weapons select Rapid unless `style=` is explicit; this differs from the upstream data list's Accurate-first ordering.
- **`accuracy` is a fraction** (0.693 = 69.3%). `ttkSeconds` is expected kill time in seconds (accounts for attack speed; not just HP/DPS).
- **`userIssues`** on every result: the calc's own warnings (e.g. wrong ammo, missing spell). Always glance at it.
- **`include={'details': True}`** returns the step-by-step audit trail — use it to *explain* a number, not just quote it.
- Kills/hr = `3600 / r['ttkSeconds']`; drops/hr = kills/hr × `osrs_math.per_roll_probability(entry)`. This is the money integration for 'is X worth farming'.

### Sidecar process lifecycle

The Node process **can never outlive your Python process** — it exits on stdin EOF, even if the parent is SIGKILLed (verified by test). So a one-shot `python3 << EOF` script leaves nothing running. On top of that:

- **Idle self-timeout**: the sidecar exits after **10 minutes** with no requests (configurable: `DpsClient(idle_ms=...)`, `0` disables). The client transparently respawns on the next request, so this is invisible in use — it only bounds forgotten/lingering sessions.
- **One-shot mode**: `DpsClient(persistent=False)` spawns a fresh sidecar per request and kills it immediately after (~130ms overhead per call). Use it for genuinely one-off questions; keep the default persistent client for multi-call sessions.

---

## Running Python scripts in this project

This project ships a `flake.nix` + `.envrc` (direnv), so **`python3` plus `numpy`/`scipy`/`pytest` — and `node`, `yarn`, `esbuild` for the DPS sidecar — are already on `PATH`** the moment you `cd` in — no `nix-shell` wrapper needed. Verify with `which python3` (it resolves to a `nix/store/.../python3-*/bin/python3`). The `osrswiki`, `osrs_math`, and `osrsdps` packages import directly from the working directory.

**Never wrap inline Python in `nix-shell -p python3 --run 'python3 -c "..."'`** in this project — single-quoted inline `-c` code breaks on f-string braces/quotes, parentheses in strings, box-drawing characters, and format specifiers like `%8,d`, costing 4–5 retries per non-trivial script. Use one of these instead, in order of preference:

```sh
# 1. Quoted heredoc — disables ALL shell interpolation, so braces/quotes/
#    box-chars/format-specs are safe. Default for one-off scripts.
python3 << 'PYEOF'
import osrs_math as m
from osrswiki import Wiki
w = Wiki()
print(m.at_least_one(1000, 1/512))
print(f"dict: {dict(a=[1,2,3])}  box: ┌─┐  fmt: {1234567:>8,d}")
PYEOF

# 2. Temp file — for anything you'll re-run or want to edit.
#    Use the `write` tool to create it, then run it:
python3 /tmp/probe.py
```

Reserve `python3 -c "one liner"` for genuinely trivial one-liners (no braces, quotes, or special characters).

**On native Windows (no Nix dev shell):** there's no `nix develop`/direnv, so invoke
the interpreter as `python` (the `python3` name is often a Microsoft Store stub) and
use a real temp/scratch dir instead of `/tmp` (which doesn't exist) — e.g. `%TEMP%`
or a project-local scratch file. The heredoc form is a POSIX-shell feature; in
PowerShell/cmd, write the script to a file and run it. Everything else (the wiki
client, math library, GIMClient, and the DPS sidecar) works identically — see the
"Native Windows" section of SETUP.md.

---

## Known Pitfalls

1. ~~`drop_sources()` RDT blind spot~~ **Fixed (v2):** the bucket-backed `drop_sources()` returns *every* DropsLine for the item, including RDT/Gem-table sources (labeled `via_rare_drop_table`; `include_rdt=False` for direct only). Caveat: the bucket's own RDT flag is sparsely populated, so RDT-via drops mostly appear *unflagged* — tell them apart by their tiny rates (e.g. 1/27,369) if it matters.

2. **Infoboxes don't include crafting/skill requirements.** `Infobox Item` has name, value, weight — NOT the level to make it. Level requirements are in prose or "Skill/Level up table" pages. For jewellery, the crafting level is on the **unstrung** item page (e.g. "Onyx amulet" not "Amulet of fury").

3. **Wiki prose rounds Jagex 256 fractions.** Prose says "59%" but the engine uses 150/256 = 58.6%. Prefer Lua module formulas (`wiki.wikitext("Module:Name")`) for exact yield/success math. `osrs_math.jagex_interp` implements the formula — you just need the CTS constants.

4. **Section names vary between pages.** "Experience costs" vs "Experience rates" vs "Experience". Always `page_info()` first. `section_index()` is case-insensitive with substring fallback. **Duplicate section names are common** (every Achievement Diary page has four "Rewards" sections, one per tier). When a name matches multiple sections, `extract`/`tables`/`drops`/`wikitext`/`html` emit a `UserWarning` and return the **first** match. To target a specific instance: pass `occurrence=N` (1-based, document order), pass a numeric `section` index, or discover them first with `section_indices(title, name)`.

5. **Training methods live on dedicated pages.** Members-only skills → `"Skill training"` (e.g. "Agility training"). Skills with F2P variants → `"Pay-to-play Skill training"`. Never use `"Free-to-play Skill training"` — strictly worse.

6. **Table indices are fragile.** Wiki editors reorder tables. Always filter by `section=`, `caption=`, or `css_class=` — never hardcode numeric indices.

7. ~~`extract()` returns empty/widget text for table-only sections~~ **Fixed (v2):** table-only sections now return a marker ("[Section X has no prose — N table(s), ~M rows. Use tables(...)]"). Follow the pointer. Also note `SectionInfo.table_count` on `page_info()` shows where the tables live before you extract.

7b. **`to_markdown()` truncates long cells; `to_dicts()` does not.** `to_markdown(max_col_width=120)` cuts cells at 120 chars with a `…` marker for compact display. When you need full cell values (XP amounts, full lamp descriptions), use `.to_dicts()` or read `cell.text` directly — never parse the truncated markdown.

8. **Data is often split across subpages.** `wiki.subpages(title)` to discover them. `page_info()` won't tell you about subpages.

9. **Quest API mapping uses RuneLite enum ordinal order, not sorted varp IDs.** The mapping is in `wiki_cache/quest_order.txt`. Don't use sorted `quests.json` keys.

10. **`wiki.resolve()` is fuzzy, `wiki.search()` is exact prefix.** Use `resolve()` to find canonical page names, `search()` for discovery. All lookups follow redirects, so calling `item()`/`monster()` directly on an alias ("D scim") also works.

11. **Drop rates with `[N]` citations** — `wiki.drops()` resolves these. The `citations` field on each entry has the source text (often the authoritative Jagex source for a rate).

12. **Multi-word infobox templates** (e.g. "Infobox Combat Achievement") — always use `wiki.infoboxes()` to auto-detect. Manual `wiki.infobox(title, "Infobox Combat")` won't match.

13. **Only true Monte Carlo functions need a `seed` for reproducibility:** `simulate`, `simulate_distribution`, `simulate_kills`, and `banked_xp_simulated` accept `seed=` (reproducible and side-effect-free — the caller's RNG state is restored). The duplicate-protection functions (`with_dup_protection_*`, `compare_protection_models`) are EXACT negative-binomial closed forms — deterministic, no seed parameter.

14. **Ironman economics: GE `price` as a value proxy, `high_alch` as realizable GP.** `osrs_math.expected_gp` defaults to `price_field='price'` and **falls back to `high_alch`** when `price` is absent (bucket `drops()` path has `high_alch` on every row but no GE `price`; HTML section path has both). So you usually don't need to pass `price_field` — the natural call works on either drop path. Pass `price_field='high_alch'` only when you want realizable alch value specifically. `drop_summary` follows the same default + fallback.

15. **Machine fractions are comma-free; display strings are not.** `rarity` keeps the wiki's formatting (`"2 × 1/1,024"`), but `rarity_fraction`/`per_roll_fraction` are canonical (`"1/1024"`). Feed the machine fields to `osrs_math`, quote the display string to the user. `"Always"` normalizes to `rarity_fraction="1/1"`.

16. **`expected_kills_for_item`/`kills_for_confidence` default `rolls_per_kill=None`** — each entry's own `rolls` field is used, so multi-roll bosses (Zulrah 2×, Grotesque Guardians 2×, Moons) give correct kill counts with no extra arguments.

17. **Multi-version monsters: filter before kill math.** `drops("Abyssal demon")` returns one full drop table *per version* (Standard + Catacombs + Wilderness…). Feeding the merged list to `expected_gp`/`expected_over_kills`/`banked_xp_from_drops` **double-counts** every shared drop. Filter first: `drops(t, version="Standard")`, or work section-by-section on the HTML path.

---

## Tooling Failures & Gaps Log

Maintain a running log of every time a tool failed, returned wrong/missing data, or lacked a needed capability. This file is the backlog for future development work on the tooling itself.

**File:** `TOOLING_GAPS.md` (project root, next to this `AGENTS.md`).

### How to use it

- **Append, don't overwrite.** Each entry is one failure/gap. Keep old entries — they're the history of what's been fixed and what hasn't.
- **Log immediately when it happens.** When a parser chokes on a page, a drop rate is missing, `GIMClient` returns stale data, a math function gives a surprising answer, or you have to route around a tool with raw `curl`/`grep` — add an entry before you move on.
- **One entry per failure.** If the same root cause hits three pages, that's one entry listing all three pages, not three entries.
- **Be specific.** Include: the exact input (page title, function call, args), what you expected, what you got, and any workaround you used to answer the user anyway.
- **Note when fixed.** When you fix a gap (in `osrswiki/`, `osrs_math/`, or the cache), update the entry with `**Fixed:** <date> — <one-line fix>` rather than deleting it. The history is useful.

### Entry template

```markdown
### YYYY-MM-DD — <short title>

- **Tool:** osrswiki.drops / osrs_math.coupon_collector_* / GIMClient.bank / ...
- **Input:** `wiki.drops("Some Boss", section="Weird table")`
- **Expected:** list of drop entries with rarity_fraction
- **Got:** `[]` (empty) — the section uses a non-standard table class
- **Workaround:** parsed `wiki.wikitext(...)` `{{DropsLine}}` calls manually
- **Status:** open
- **Fixed:** (leave blank until fixed; then: `YYYY-MM-DD — added X parser fallback`)
```

### What to log (non-exhaustive)

- A wiki page where `extract()` returns UI boilerplate instead of content (should've used `tables()`).
- A drop rate that's missing or wrong in `wiki.drops()` output.
- An infobox the auto-detector (`infoboxes()`) missed.
- A monster/item page with no standard infobox.
- `GIMClient.bank()` returning stale data (bank not opened in-game).
- A quest the API can't resolve (`quest_name()` returns `Quest #N`).
- An `osrs_math` function that gives a surprising or wrong answer (include the exact call).
- A needed function that doesn't exist yet (a gap to fill).
- Anytime you fall back to raw `curl`, `grep`, or hand-parsing because the tool wouldn't do the job — that's a gap by definition.

### Why this matters

The tools are the leverage that makes this project work. Every routed-around failure is a future tax — the same page or pattern will bite again next session. Logging them turns one-off pain into a concrete, fixable backlog. **When you fix a gap, fix it in the library — don't route around it.** The investment pays off every future session.
