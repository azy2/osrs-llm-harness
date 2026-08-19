# DpsClient reference

`DpsClient` wraps the OSRS Wiki DPS calculator in a local Node sidecar. The
calculator revision is pinned to `c3831b09`, and its equipment, monster, and
spell data are vendored. Compare current facts with `osrs-wiki` for new or
rebalanced content and report disagreements.

```python
from osrsdps import DpsClient
dps = DpsClient()
```

Keep one client for a multi-call session. The sidecar starts lazily.

## Core calls

```python
r = dps.dps(
    "Abyssal demon",
    skills={"atk": 80, "str": 82},
    prayers=["piety"],
    potions=["super combat"],
    equipment={"weapon": "Abyssal whip", "body": "Fighter torso"},
    buffs={"onSlayerTask": True},
)
print(DpsClient.summary(r))

# Live levels and worn item IDs.
r = dps.from_gim("Vorkath", prayers=["piety"])

# Overlay explicit items on worn gear.
r = dps.from_gim(
    "Vorkath",
    equipment={"weapon": "Abyssal whip"},
    use_equipped=True,
)

# Multiple loadouts against one monster.
resp = dps.calc([loadout_a, loadout_b], monster={"name": "Abyssal demon"})

# Incoming damage, kill-time distribution, and parameter sweeps.
r = dps.reverse(loadout, {"name": "Abyssal demon"})
r = dps.ttk(loadout, {"name": "Abyssal demon"})
r = dps.compare(
    "player_strength_level",
    "player_dps",
    loadout,
    {"name": "Abyssal demon"},
)

# Discovery and preflight resolution.
dps.lookup_equipment("whip")
dps.resolve_equipment(["Amulet of glory (3)", "Mixed hide legs"])
dps.lookup_monster("vorkath")

# Full sidecar request.
dps.raw({
    "type": "calc",
    "loadouts": [loadout],
    "monster": monster,
    "include": {"details": True, "hitDist": True},
})
```

Common result fields include `maxHit`, `accuracy`, `dps`, `ttkSeconds`,
`expectedHit`, `maxAttackRoll`, `npcDefRoll`, `attackSpeedTicks`, `userIssues`,
`resolvedEquipment`, `combatStyle`, and weapon `spec` data when available.

## Player specification

All fields are optional.

| Field | Meaning |
|---|---|
| `skills` | Levels keyed by `atk`, `def`, `hp`, `magic`, `prayer`, `ranged`, `str`, `mining`, or `herblore`. Unspecified levels default to 99. |
| `boosts` | Raw deltas for the same skills. Potions and boosts combine by taking the per-stat maximum. |
| `potions` | Display or enum names such as `super combat` or `ranging potion`. |
| `prayers` | Case-insensitive prayer names. |
| `spell` | A spell such as `fire surge`. Supplied spells default to manual cast. |
| `equipment` | A slot mapping or list of names and IDs. Mapping values may be a name, numeric ID, or `{name?, id?, version?}`. |
| `style` | Combat style such as `lash`, `rapid`, or `autocast`. |
| `buffs` | Context flags listed below. All default to false or zero. |
| `attackSpeed` | Explicit attack speed in ticks; otherwise calculated from the weapon. |

Canonical equipment slots are `head`, `cape`, `neck`, `ammo`, `weapon`,
`body`, `shield`, `legs`, `hands`, `feet`, and `ring`. Common aliases such as
`amulet`, `torso`, `chaps`, `boots`, and `gloves` resolve to those slots.

Supported buff keys are `onSlayerTask`, `inWilderness`, `kandarinDiary`,
`chargeSpell`, `markOfDarknessSpell`, `forinthrySurge`, `soulreaperStacks`,
`baAttackerLevel`, `chinchompaDistance`, and `usingSunfireRunes`.

## Monster specification

Use a name, `Name#Version`, `{'name': ..., 'version': ...}`, or an exact ID.
Ambiguous names default to the `Standard` version. The optional `inputs` map
accepts `monsterCurrentHp`, `defenceReductions`, `toaInvocationLevel`,
`isFromCoxCm`, `partySize`, and other calculator inputs. Defence-reduction keys
include `dwh`, `bgs`, `arclight`, `elderMaul`, `vulnerability`, and `accursed`.
Set current HP for partial-HP mechanics such as ruby bolt procs.

## Resolution and interpretation

- Alias families resolve functionally equivalent charged states. Usable states
  win over inactive or broken states. Inspect `resolvedEquipment` and
  `combatStyle` after every calculation.
- Exact IDs are the safest input. `lookup_equipment()` returns a ready-to-use
  `{id: ...}` value. `from_gim()` uses worn IDs and falls back to names only
  when the pinned dataset lacks an ID.
- Standard bows, crossbows, and thrown weapons default to Rapid. Other weapon
  groups use their first style.
- A supplied spell defaults to Manual Cast. Pass `style='autocast'` or
  `style='defensive autocast'` when supported and intended.
- `accuracy` is a fraction. `ttkSeconds` is expected kill time and includes
  attack speed.
- `userIssues` contains calculator warnings such as missing ammo or an invalid
  spell. Resolve relevant warnings before using the output.
- `include={'details': True}` returns the calculation audit trail.
- `3600 / ttkSeconds` is a combat-only ceiling. Add all noncombat downtime
  before presenting practical kills per hour.

## Process lifecycle

The sidecar exits on stdin EOF and cannot outlive the Python process. It also
exits after ten idle minutes by default; the client respawns it on the next
request. Set `DpsClient(idle_ms=...)` to change the timeout or `0` to disable
it.

`DpsClient(persistent=False)` starts and stops a sidecar for every request. It
adds roughly 130 ms per call and fits one-shot calculations.
