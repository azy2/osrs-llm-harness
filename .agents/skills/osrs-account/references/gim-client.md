# GIMClient Reference

### `GIMClient` — live player data (check before asking the user)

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

**Quest mapping pitfall:** API quest arrays use RuneLite enum ordinal order,
not sorted varp IDs. Use `wiki_cache/quest_order.txt`; never derive the mapping
by sorting `quests.json` keys.

**Proper order when an answer depends on game facts:** Wiki the factual content → `GIMClient` to ground it in the user's actual account (do they have the level? the item? the quest done? the diary tier?) → `osrs_math` for the calculation. Pure account-state lookups can go directly to `GIMClient`. For diary requirements (e.g. Kandarin diary magic secateurs bonus, the flat +10/13/17/25 in `jagex_interp`), check `c.diary("kandarin")` to see which tiers are complete before applying the bonus.
