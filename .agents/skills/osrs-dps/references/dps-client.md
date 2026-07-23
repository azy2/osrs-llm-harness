# DpsClient Reference

## DPS Tool (osrsdps)

```python
from osrsdps import DpsClient
dps = DpsClient()   # spawns the Node sidecar lazily; keep one client per session
```

Headless interface to the **OSRS Wiki DPS calculator** ([weirdgloop/osrs-dps-calc](https://github.com/weirdgloop/osrs-dps-calc)) — the same engine behind the wiki's web calc, running locally via a bundled Node sidecar (`dps_calc/sidecar.bundle.mjs`, JSON-lines over stdio). Full-fidelity: special attacks, slayer helm, demonbane, raid scaling, weakness, powered staves, hit/TTK distributions, NPC→player damage.

**Calc rev is pinned** (`c3831b09`); game data (equipment/monsters/spells JSON) is vendored with it, not fetched live. Verify current stats and changed mechanics with `osrs-wiki` before trusting calculations for recently added or rebalanced content. If the live Wiki and pinned dataset disagree, report the mismatch rather than silently using remembered or substituted values.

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
| `spell` | `'fire surge'` etc. | selects 5-tick Manual Cast by default; pass `style='autocast'` explicitly when supported |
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
- **A supplied spell defaults to Manual Cast.** This prevents a staff's first melee style from silently overriding the spell. Pass `style='autocast'` or `style='defensive autocast'` explicitly when the weapon supports it. Results expose the resolved `spell` and `combatStyle`.
- **`accuracy` is a fraction** (0.693 = 69.3%). `ttkSeconds` is expected kill time in seconds (accounts for attack speed; not just HP/DPS).
- **`userIssues`** on every result: the calc's own warnings (e.g. wrong ammo, missing spell). Always glance at it.
- **`include={'details': True}`** returns the step-by-step audit trail — use it to *explain* a number, not just quote it.
- `3600 / r['ttkSeconds']` is a **combat-only theoretical ceiling**, not a complete kills/hour estimate. Include respawn, travel, banking, phase transitions, unavoidable mechanics, and other downtime before deriving practical kills/hour; then multiply by `osrs_math.per_roll_probability(entry)` for drops/hour.

### Sidecar process lifecycle

The Node process **can never outlive your Python process** — it exits on stdin EOF, even if the parent is SIGKILLed (verified by test). So a one-shot `python3 << EOF` script leaves nothing running. On top of that:

- **Idle self-timeout**: the sidecar exits after **10 minutes** with no requests (configurable: `DpsClient(idle_ms=...)`, `0` disables). The client transparently respawns on the next request, so this is invisible in use — it only bounds forgotten/lingering sessions.
- **One-shot mode**: `DpsClient(persistent=False)` spawns a fresh sidecar per request and kills it immediately after (~130ms overhead per call). Use it for genuinely one-off questions; keep the default persistent client for multi-call sessions.

---
