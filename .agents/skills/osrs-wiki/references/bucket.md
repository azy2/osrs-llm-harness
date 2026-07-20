# Drop Data and Bucket Reference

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
