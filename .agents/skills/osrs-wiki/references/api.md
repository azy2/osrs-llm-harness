# osrswiki API Reference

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

### `Table` object (from `wiki.tables()`)

Attributes: `.rows`, `.headers`, `.data_rows`, `.caption`, `.section`, `.css_class`, `.is_drop_table`, `.is_navbox`. Methods: `.to_dicts()` → `list[dict]` (**full untruncated cell text** — use this when you need complete cell values), `.to_markdown(max_col_width=120)` → compact str (long cells truncated with `…`; pass `max_col_width=None` to disable). Filter with `filter_tables(tables, section=, caption=, css_class=, drop_tables_only=)` — **never hardcode numeric indices** (editors reorder tables).

---
