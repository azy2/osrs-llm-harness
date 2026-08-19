# Drop data and Bucket reference

## `wiki.drops()` fields

Drop dictionaries contain only available fields, so access optional data with
`.get()`.

| Field | Meaning |
|---|---|
| `name` | Item name with membership markers removed. |
| `quantity` | Raw quantity text, such as `42–54 (noted)`. |
| `rarity` | Display rarity, including commas, roll notation, and citations. |
| `rarity_fraction` | Canonical comma-free fraction. `Always` becomes `1/1`. |
| `rarity_percent` | HTML-path percentage when present. |
| `rolls` | Rolls per kill or completion. |
| `per_roll_fraction` | Canonical per-roll fraction. |
| `per_roll_percent` | Per-roll percentage at four-decimal precision. |
| `quantity_min`, `quantity_max` | Parsed quantity bounds. |
| `quantity_noted` | Whether the quantity is noted. |
| `price` | GE price from the HTML section path. Use only as an ironman rarity or utility proxy. |
| `high_alch` | Realizable per-unit alch value, present on Bucket-path rows. |
| `notes` | Alternate-rate, free-to-play, or other notes. |
| `citations` | Resolved numeric and named citation text from the HTML path. |
| `version` | Source version from the Bucket path. |
| `drop_type` | Activity type, such as combat, thieving, or reward. |
| `league_region` | League region data. |
| `level` | Source level. |
| `section`, `table_caption` | HTML table provenance. |
| `rare_drop_table` | Bucket RDT flag. This field is sparse and does not label every indirect RDT row. |

Use `rarity_fraction` or `per_roll_fraction` for calculations. Preserve
`rarity` for display.

## `wiki.drop_sources()` fields

Each source row may contain `source`, `version`, `level`, `quantity`, `rarity`,
`rarity_fraction`, `league_region`, `drop_type`, and
`via_rare_drop_table`. Direct rows come first. Bucket-backed results cover Rare
and Gem Drop Table sources as well as direct sources, though the indirect flag
is incomplete because the underlying Wiki field is sparse.

## Raw Bucket queries

The convenience methods `item_data`, `monster_data`, `drops`, and
`drop_sources` cover common cases. Use a raw query for custom selection:

```python
from osrswiki import Or

rows = (
    wiki.bucket_query("dropsline")
    .where("item_name", "Abyssal whip")
    .where(Or(
        ("page_name", "Abyssal demon"),
        ("page_name", "Unsired"),
    ))
    .select("page_name", "page_name_sub", "drop_json")
    .limit(50)
    .run()
)
```

Available buckets include `dropsline`, `infobox_item`, and
`infobox_monster`. Check `osrswiki.BUCKET_SCHEMAS` for validated field names.
Every row also has `page_name`, `page_name_sub`, and `subversion`.

`dropsline.drop_json` is a JSON string containing the dropped item, quantity,
quantity bounds, rarity, rolls, per-unit high alch value, drop type, source
level, league region, and notes.

Every query requires `.select(...)`. Returned values are typed. For a raw
string, call:

```python
wiki.bucket_run(
    "bucket('dropsline').where(...).select(...).run()"
)
```

The raw query must end in `.run()`; otherwise the API returns a query plan and
the client raises with a hint.
