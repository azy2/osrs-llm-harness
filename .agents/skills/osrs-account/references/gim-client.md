# GIMClient reference

`GIMClient` fetches live account data from groupiron.men. Account responses are
never cached. Static item names, quest names, quest order, and diary labels
come from `wiki_cache/`.

```python
from osrs_math import GIMClient
c = GIMClient()
```

## Credential resolution

Each credential resolves in this order:

1. Explicit `GIMClient(group=..., token=..., player=...)` argument.
2. `GIM_GROUP`, `GIM_TOKEN`, or `GIM_PLAYER` environment variable for headless
   or CI use.
3. The OS credential store through `osrs_math/credstore.py`.

For onboarding, run `python setup.py` from the project root. It opens a separate
interactive terminal where the user enters the hidden token, stores the
credentials, and verifies them. Running `scripts/gim_onboard.py` from an agent
shell fails because it requires interactive input.

## Methods

| Method | Result |
|---|---|
| `c.fetch()` | Structured `dict` containing username, skills, inventory, equipment, bank, rune pouch, seed vault, quests, stats, position, and `last_updated`. |
| `c.skill(name=None)` | One fuzzy-matched skill or all 23 skills. Aliases such as `hp`, `str`, and `craft` work. |
| `c.inventory(query=None)` | Inventory, optionally filtered. |
| `c.equipment(query=None)` | Worn equipment, optionally filtered. |
| `c.bank(query=None)` | Bank, inventory, rune pouch, and equipment combined. Use this for item searches. |
| `c.bank_find(query)` | Alias for `c.bank(query)`. |
| `c.seed_vault(query=None)` | Seed vault contents. |
| `c.rune_pouch()` | Rune pouch contents. |
| `c.quest(query=None)` | Quest summary or fuzzy matches with `completed`, `started`, or `not started` status. |
| `c.position()` | Coordinates, plane, and inferred area. |
| `c.diary(query=None)` | All-region tier summary or one fuzzy-matched region with per-tier counts and incomplete tasks. |
| `c.stats()` | Hitpoints, prayer, run energy, world, and position. |
| `c.total_level()` | Total level. |
| `c.summary()` | Multiline account snapshot. |
| `c.item_name(item_id)` | Item ID to name. |
| `c.quest_name(idx)` | API quest-array index to name. |

## Quest and diary details

Quest status codes are `0` for started, `1` for not started, and `2` for
completed.

The API quest array uses RuneLite enum ordinal order. Resolve it with
`wiki_cache/quest_order.txt`; sorting the varp IDs in `quests.json` produces the
wrong mapping.

Diary completion is decoded from `diary_vars` with the same bit and value table
used by groupiron.men. Labels in `wiki_cache/diary_data.json` are fetched on
first use. For mechanics tied to a diary tier, verify the mechanic with the
Wiki, then call the matching region, such as `c.diary("kandarin")`, before
applying it.
