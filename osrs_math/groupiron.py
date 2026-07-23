"""Group Ironman Tracker client — live OSRS account data.

Folded in from the legacy ``groupiron.py``. Resolves item IDs, quest indices,
and skill XPs into human-readable English output. All data fetching is live
(no caching of API responses) — every :meth:`GIMClient.fetch` hits the live
API. Static lookup tables (items, quest names) are loaded from ``wiki_cache/``.

Quick queries (all return English strings)::

    from osrs_math import GIMClient
    c = GIMClient()
    c.skill("magic")          # "Magic: Level 76 (1,586,913 XP)"
    c.bank("ranarr")          # search all containers (bank+inv+rune pouch+gear)
    c.quest("Dragon Slayer")  # multi-line; fuzzy matches all quests with status
    c.position()              # "(x, y, plane) — Area name"
    c.summary()               # everything at a glance
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from typing import Any

from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────
BASE_URL = "https://groupiron.men/api"
# wiki_cache lives at the project root (one level up from this package).
_CACHE_DIR = Path(__file__).resolve().parent.parent / "wiki_cache"
ITEMS_FILE = _CACHE_DIR / "items.json"
QUESTS_FILE = _CACHE_DIR / "quests.json"
QUEST_ORDER_FILE = _CACHE_DIR / "quest_order.txt"  # varp IDs in RuneLite enum order
DIARY_DATA_FILE = _CACHE_DIR / "diary_data.json"  # task labels, fetched from groupiron.men
DIARY_DATA_URL = "https://groupiron.men/data/diary_data.json"

# Achievement Diary tier order.
DIARY_TIERS = ["Easy", "Medium", "Hard", "Elite"]

# The 12 diary regions, in wiki/display order.
DIARY_REGIONS = [
    "Ardougne", "Desert", "Falador", "Fremennik", "Kandarin", "Karamja",
    "Kourend & Kebos", "Lumbridge & Draynor", "Morytania", "Varrock",
    "Western Provinces", "Wilderness",
]

# Decoder table for the GIM API ``diary_vars`` array — a verbatim port of
# the groupiron.men website's ``parseDiaryData`` JS. Each tier is a list of
# "checks" evaluated against the packed, signed-int varp array. Check kinds:
#   ("bit", idx, bit)  — (uint32(varp[idx]) >> bit) & 1
#   ("eq",   idx, val) — uint32(varp[idx]) == val
#   ("or",   a, b)     — a | b  (a, b are themselves bit checks)
# The i-th check in a tier maps to the i-th task in diary_data.json's label
# list for that region/tier (verified: every tier's check count == label
# count). Karamja Easy/Medium/Hard use exact-value comparisons rather than
# bit tests because its diary predates the bit-packed varp format.

# Single/two-letter shorthand used in the summary view (El avoids Easy/Elite
# collision).
_TIER_SHORT = {"Easy": "E", "Medium": "M", "Hard": "H", "Elite": "El"}
_DIARY_TABLE = {
    "Ardougne": {
        "Easy":   [("bit",0,b) for b in [0,1,2,4,5,6,7,9,11,12]],
        "Medium": [("bit",0,b) for b in [13,14,15,16,17,18,19,20,21,23,24,25]],
        "Hard":   [("bit",0,b) for b in [26,27,28,29,30,31]] +
                  [("bit",1,b) for b in [0,1,2,3,4,5]],
        "Elite":  [("bit",1,b) for b in [6,7,9,8,10,11,12,13]],
    },
    "Desert": {
        "Easy":   [("bit",2,b) for b in [1,2,3,4,5,6,7,8,9,10,11]],
        "Medium": [("bit",2,b) for b in [12,13,14,15,16,17,18,19,20,21]] +
                  [("or", ("bit",2,22), ("bit",3,9))] +
                  [("bit",2,b) for b in [23]],
        "Hard":   [("bit",2,b) for b in [24,25,26,27,28,29,30,31]] +
                  [("bit",3,b) for b in [0,1]],
        "Elite":  [("bit",3,b) for b in [2,4,5,6,7,8]],
    },
    "Falador": {
        "Easy":   [("bit",4,b) for b in [0,1,2,3,4,5,6,7,8,9,10]],
        "Medium": [("bit",4,b) for b in [11,12,13,14,15,16,17,18,20,21,22,23,24,25]],
        "Hard":   [("bit",4,b) for b in [26,27,28,29,30,31]] +
                  [("bit",5,b) for b in [0,1,2,3,4]],
        "Elite":  [("bit",5,b) for b in [5,6,7,8,9,10]],
    },
    "Fremennik": {
        "Easy":   [("bit",6,b) for b in [1,2,3,4,5,6,7,8,9,10]],
        "Medium": [("bit",6,b) for b in [11,12,13,14,15,17,18,19,20]],
        "Hard":   [("bit",6,b) for b in [21,23,24,25,26,27,28,29,30]],
        "Elite":  [("bit",6,31)] + [("bit",7,b) for b in [0,1,2,3,4]],
    },
    "Kandarin": {
        "Easy":   [("bit",8,b) for b in [1,2,3,4,5,6,7,8,9,10,11]],
        "Medium": [("bit",8,b) for b in [12,13,14,15,16,17,18,19,20,21,22,23,24,25]],
        "Hard":   [("bit",8,b) for b in [26,27,28,29,30,31]] +
                  [("bit",9,b) for b in [0,1,2,3,4]],
        "Elite":  [("bit",9,b) for b in [5,6,7,8,9,10,11]],
    },
    "Karamja": {
        "Easy":   [("eq",23,5),("eq",24,1),("eq",25,1),("eq",26,1),("eq",27,1),
                  ("eq",28,1),("eq",29,1),("eq",30,5),("eq",31,1),("eq",32,1)],
        "Medium": [("eq",i,1) for i in range(33,52)],
        "Hard":   [("eq",52,1),("eq",53,1),("eq",54,1),("eq",55,1),("eq",56,1),
                  ("eq",57,1),("eq",58,1),("eq",59,5),("eq",60,1),("eq",61,1)],
        "Elite":  [("bit",10,b) for b in [1,2,3,4,5]],
    },
    "Kourend & Kebos": {
        "Easy":   [("bit",11,b) for b in [1,2,3,4,5,6,7,8,9,10,11,12]],
        "Medium": [("bit",11,b) for b in [25,13,14,15,21,16,17,18,19,22,20,23,24]],
        "Hard":   [("bit",11,b) for b in [26,27,28,29,31,30]] +
                  [("bit",12,b) for b in [0,1,2,3]],
        "Elite":  [("bit",12,b) for b in [4,5,6,7,8,9,10,11]],
    },
    "Lumbridge & Draynor": {
        "Easy":   [("bit",13,b) for b in [1,2,3,4,5,6,7,8,9,10,11,12]],
        "Medium": [("bit",13,b) for b in [13,14,15,16,17,18,19,20,21,22,23,24]],
        "Hard":   [("bit",13,b) for b in [25,26,27,28,29,30,31]] +
                  [("bit",14,b) for b in [0,1,2,3]],
        "Elite":  [("bit",14,b) for b in [4,5,6,7,8,9]],
    },
    "Morytania": {
        "Easy":   [("bit",15,b) for b in [1,2,3,4,5,6,7,8,9,10,11]],
        "Medium": [("bit",15,b) for b in [12,13,14,15,16,17,18,19,20,21,22]],
        "Hard":   [("bit",15,b) for b in [23,24,25,26,27,28,29,30]] +
                  [("bit",16,b) for b in [1,2]],
        "Elite":  [("bit",16,b) for b in [3,4,5,6,7,8]],
    },
    "Varrock": {
        "Easy":   [("bit",17,b) for b in [1,2,3,4,5,6,7,8,9,10,11,12,13,14]],
        "Medium": [("bit",17,b) for b in [15,16,18,19,20,21,22,23,24,25,26,27,28]],
        "Hard":   [("bit",17,b) for b in [29,30,31]] +
                  [("bit",18,b) for b in [0,1,2,3,4,5,6]],
        "Elite":  [("bit",18,b) for b in [7,8,9,10,11]],
    },
    "Western Provinces": {
        "Easy":   [("bit",19,b) for b in [1,2,3,4,5,6,7,8,9,10,11]],
        "Medium": [("bit",19,b) for b in [12,13,14,15,16,17,18,19,20,21,22,23,24]],
        "Hard":   [("bit",19,b) for b in [25,26,27,28,29,30,31]] +
                  [("bit",20,b) for b in [0,1,2,3,4,5]],
        "Elite":  [("bit",20,b) for b in [6,7,8,9,12,13,14]],
    },
    "Wilderness": {
        "Easy":   [("bit",21,b) for b in [1,2,3,4,5,6,7,8,9,10,11,12]],
        "Medium": [("bit",21,b) for b in [13,14,15,16,18,19,20,21,22,23,24]],
        "Hard":   [("bit",21,b) for b in [25,26,27,28,29,30,31]] +
                  [("bit",22,b) for b in [0,1,2]],
        "Elite":  [("bit",22,b) for b in [3,5,7,8,9,10,11]],
    },
}

# GIM credentials resolve per-field from: constructor args → GIM_GROUP /
# GIM_TOKEN / GIM_PLAYER env vars → the OS credential store (populated by
# `python setup.py` onboarding — see SETUP.md step 3). Never hardcode them
# here or put them in a file: the token is a secret and this repo is public.

# Skill order in GIM API (alphabetical)
SKILL_ORDER = [
    "Agility", "Attack", "Construction", "Cooking", "Crafting",
    "Defence", "Farming", "Firemaking", "Fishing", "Fletching",
    "Herblore", "Hitpoints", "Hunter", "Magic", "Mining",
    "Prayer", "Ranged", "Runecraft", "Slayer", "Smithing",
    "Strength", "Thieving", "Woodcutting",
]

SKILL_ALIASES = {
    "hp": "Hitpoints", "str": "Strength", "atk": "Attack",
    "def": "Defence", "range": "Ranged", "ranged": "Ranged",
    "rc": "Runecraft", "runecrafting": "Runecraft",
    "wc": "Woodcutting", "fm": "Firemaking",
    "con": "Construction", "herb": "Herblore",
    "slay": "Slayer", "thief": "Thieving", "craft": "Crafting",
    "fletch": "Fletching", "fish": "Fishing", "farm": "Farming",
    "smith": "Smithing", "mine": "Mining", "hunt": "Hunter",
    "agil": "Agility", "cook": "Cooking",
}

QUEST_STATUS = {0: "started", 1: "not started", 2: "completed"}

AREA_NAMES = {
    (2944, 3136, 3136, 3392): "Falador area",
    (3136, 3328, 3136, 3392): "Barbarian Village / Edgeville",
    (2560, 2752, 3136, 3392): "Ardougne area",
    (3136, 3328, 2816, 3136): "Draynor / Lumbridge",
    (3008, 3136, 3264, 3392): "Rimmington / Port Sarim",
    (2688, 2880, 3136, 3392): "Seers' Village / Catherby",
    (2560, 2752, 2752, 3136): "Yanille",
    (3200, 3392, 3136, 3392): "Varrock area",
    (3200, 3456, 2944, 3136): "Al Kharid",
    (2432, 2624, 3008, 3200): "Rellekka",
    (1728, 1920, 3136, 3392): "Civitas illa Fortis / Varlamore",
    (1472, 1728, 3392, 3648): "Cam Torum / Aldarin",
    (3520, 3776, 3136, 3392): "Morytania / Canifis",
    (3008, 3264, 3392, 3648): "Taverley / Burthorpe",
    (2944, 3136, 2752, 3008): "Karamja / Brimhaven",
    (1408, 1600, 3456, 3648): "Kourend Castle",
    (1152, 1472, 3520, 3776): "Hosidius",
    (1472, 1728, 3520, 3776): "Shayzien",
    (1472, 1728, 3200, 3456): "Lovakengj",
    (1664, 1856, 3776, 3904): "Arceuus",
    (1152, 1408, 3264, 3520): "Piscarilius",
}

# XP → level resolution comes from the canonical table in osrs_math.xp —
# do NOT duplicate it here.
from .xp import level_for_xp


def _load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ═══════════════════════════════════════════════════════════════════
# Client
# ═══════════════════════════════════════════════════════════════════


class MissingCredentialsError(RuntimeError):
    """No GIM credentials found in args, environment, or the OS store."""

    def __init__(self) -> None:
        super().__init__(
            "GIM credentials not configured. Run `python setup.py` (project "
            "root; safe for agents to run) — it opens the interactive "
            "onboarding in a new terminal window where the USER enters the "
            "group name, API token, and player RSN; they go to the OS "
            "credential store, never through code, files, or chat. "
            "Headless/CI alternative: set the GIM_GROUP / GIM_TOKEN / "
            "GIM_PLAYER env vars. See SETUP.md step 3."
        )


def _resolve_credentials(
    group: str | None, token: str | None, player: str | None
) -> tuple[str, str, str | None]:
    """Fill each field from args → env → OS credential store.

    ``group`` and ``token`` are required (raises
    :class:`MissingCredentialsError` if unresolvable); ``player`` may be
    ``None``, in which case :meth:`GIMClient.fetch` takes the group's first
    member.
    """
    group = group or os.environ.get("GIM_GROUP") or None
    token = token or os.environ.get("GIM_TOKEN") or None
    player = player or os.environ.get("GIM_PLAYER") or None
    if group is None or token is None or player is None:
        from . import credstore
        stored = credstore.load_gim_credentials() or {}
        group = group or stored.get("group") or None
        token = token or stored.get("token") or None
        player = player or stored.get("player") or None
    if group is None or token is None:
        raise MissingCredentialsError()
    return group, token, player


class GIMClient:
    """Client for the Group Ironman Tracker API with English output."""

    def __init__(self, group: str | None = None, token: str | None = None,
                 player: str | None = None):
        self.group, self.token, self.player = _resolve_credentials(
            group, token, player)
        self._headers = {
            "Authorization": self.token,
            "User-Agent": "Mozilla/5.0 (osrs-tools/1.0)",
            "Accept": "application/json",
        }
        self._items: dict | None = None
        self._quests: dict | None = None
        self._quest_order: list[int] | None = None
        self._diary_data: dict | None = None

    # ── Fetching & parsing ───────────────────────────────────────

    def _fetch(self, path: str, params: dict | None = None) -> Any:
        url = f"{BASE_URL}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=self._headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else None

    def fetch(self) -> dict:
        """Fetch and parse group data. Always live — no caching.

        Credential presence is enforced at construction (``__init__`` raises
        :class:`MissingCredentialsError`); ``player`` may legitimately be
        empty — the first real group member is used.
        """
        raw = self._fetch(
            f"/group/{self.group}/get-group-data",
            {"from_time": "2024-01-01T00:00:00Z"},
        )
        player = None
        for item in raw:
            name = item.get("name")
            if name == "@SHARED" or "skills" not in item:
                continue
            # If a player name is configured, match it exactly
            # (case-insensitive); otherwise take the first real member.
            if self.player and name.lower() != self.player.lower():
                continue
            player = item
            break
        if player is None:
            who = f"'{self.player}' in " if self.player else ""
            raise ValueError(f"No player data for {who}group '{self.group}' — "
                             "check group/token/player (see SETUP.md)")
        return {
            "username": player.get("name", "?"),
            "skills": self._parse_skills(player.get("skills", [])),
            "inventory": self._parse_pairs(player.get("inventory", [])),
            "equipment": self._parse_pairs(player.get("equipment", [])),
            "bank": self._parse_pairs(player.get("bank", [])),
            "rune_pouch": self._parse_pairs(player.get("rune_pouch", [])),
            "seed_vault": self._parse_pairs(player.get("seed_vault", [])),
            "quests": player.get("quests", []),
            "stats": self._parse_stats(player.get("stats", [])),
            "position": self._parse_position(player.get("coordinates", [])),
            "diary_vars": player.get("diary_vars", []),
            "last_updated": player.get("last_updated"),
        }

    @staticmethod
    def _parse_skills(arr: list) -> dict:
        return {
            name: {"xp": arr[i], "level": level_for_xp(arr[i])}
            for i, name in enumerate(SKILL_ORDER)
            if i < len(arr)
        }

    @staticmethod
    def _parse_pairs(arr: list) -> dict:
        result: dict[int, int] = {}
        for i in range(0, len(arr) - 1, 2):
            item_id, qty = arr[i], arr[i + 1]
            if item_id > 0 and qty > 0:
                result[item_id] = qty
        return result

    @staticmethod
    def _parse_stats(arr: list) -> dict:
        """Decode the tracker stats array.

        Current groupiron.men payloads contain current/max HP, current/max
        Prayer, world, then run energy. Older four-field payloads used the
        former compact HP/Prayer/Energy/World layout, so retain that fallback.
        """
        if len(arr) >= 6:
            return {
                "hp": arr[0],
                "hp_max": arr[1],
                "prayer": arr[2],
                "prayer_max": arr[3],
                "world": arr[4],
                "energy": arr[5],
            }
        return {
            "hp": arr[0] if len(arr) > 0 else None,
            "hp_max": None,
            "prayer": arr[1] if len(arr) > 1 else None,
            "prayer_max": None,
            "energy": arr[2] if len(arr) > 2 else None,
            "world": arr[3] if len(arr) > 3 else None,
        }

    @staticmethod
    def _parse_position(arr: list) -> dict:
        return {
            "x": arr[0] if len(arr) > 0 else None,
            "y": arr[1] if len(arr) > 1 else None,
            "plane": arr[2] if len(arr) > 2 else None,
        }

    # ── Name resolution ─────────────────────────────────────────

    def _load_items(self) -> None:
        if self._items is None:
            self._items = _load_json(ITEMS_FILE)

    def _load_quests(self) -> None:
        if self._quests is None:
            self._quests = _load_json(QUESTS_FILE)

    # ── Achievement Diary ─────────────────────────────────────────

    @staticmethod
    def _uint32(v: int) -> int:
        """Interpret a (possibly negative) API int as a 32-bit unsigned value.

        The GIM API ships ``diary_vars`` as signed ints (e.g. ``-4195593``);
        the website decodes with JS ``>>>`` (unsigned shift), so we mask with
        ``0xFFFFFFFF`` to match.
        """
        return v & 0xFFFFFFFF

    @classmethod
    def _eval_check(cls, check: tuple, varps: list) -> bool:
        kind = check[0]
        if kind == "bit":
            _, idx, bit = check
            if idx >= len(varps):
                return False
            return ((cls._uint32(varps[idx]) >> bit) & 1) == 1
        if kind == "eq":
            _, idx, val = check
            if idx >= len(varps):
                return False
            return cls._uint32(varps[idx]) == (val & 0xFFFFFFFF)
        if kind == "or":
            return cls._eval_check(check[1], varps) or cls._eval_check(check[2], varps)
        return False

    @classmethod
    def _decode_diaries(cls, diary_vars: list) -> dict[str, dict[str, list[bool]]]:
        """Decode the raw ``diary_vars`` array into per-region/tier task booleans.

        Returns ``{region: {tier: [True/False, ...]}}`` where the list order
        matches the task-label order in ``diary_data.json``.
        """
        result: dict[str, dict[str, list[bool]]] = {}
        for region, tiers in _DIARY_TABLE.items():
            result[region] = {}
            for tier, checks in tiers.items():
                result[region][tier] = [cls._eval_check(c, diary_vars) for c in checks]
        return result

    def _diary_labels(self) -> dict:
        """Load diary task labels, fetching+caching from groupiron.men once.

        Unlike items.json/quests.json (pre-seeded), diary_data.json is fetched
        on first use and cached to ``wiki_cache/diary_data.json``. This is a
        documented one-time network fetch in an otherwise-live client.
        """
        if self._diary_data is None:
            if DIARY_DATA_FILE.exists():
                self._diary_data = _load_json(DIARY_DATA_FILE)
            else:
                req = urllib.request.Request(
                    DIARY_DATA_URL, headers={"User-Agent": "Mozilla/5.0 (osrs-tools/1.0)"}
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    self._diary_data = json.loads(resp.read().decode("utf-8"))
                DIARY_DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
                with open(DIARY_DATA_FILE, "w", encoding="utf-8") as f:
                    json.dump(self._diary_data, f, indent=1)
        return self._diary_data

    def diary(self, query: str | None = None) -> str:
        """Achievement Diary completion as an English string.

        No arg: summary across all 12 regions — which tiers are complete and
        a count of regions fully complete.

        With a region name (fuzzy, e.g. ``"kand"``, ``"kourend"``, ``"lum"``):
        per-tier completion plus a list of the remaining (incomplete) tasks
        for the matching region(s). Match-all-words semantics, same as
        :meth:`quest`.
        """
        data = self.fetch()
        decoded = self._decode_diaries(data["diary_vars"])

        def tier_done(region: str, tier: str) -> bool:
            return all(decoded[region][tier])

        def region_done(region: str) -> bool:
            return all(tier_done(region, t) for t in DIARY_TIERS)

        if query is None:
            regions_complete = sum(1 for r in DIARY_REGIONS if region_done(r))
            tiers_complete = sum(
                1 for r in DIARY_REGIONS for t in DIARY_TIERS if tier_done(r, t)
            )
            total_tiers = len(DIARY_REGIONS) * len(DIARY_TIERS)
            lines = [
                f"Diaries: {regions_complete}/{len(DIARY_REGIONS)} regions complete, "
                f"{tiers_complete}/{total_tiers} tiers complete"
            ]
            for r in DIARY_REGIONS:
                marks = " ".join(
                    ("✓" if tier_done(r, t) else "✗") + _TIER_SHORT[t] for t in DIARY_TIERS
                )
                tag = "  COMPLETE" if region_done(r) else ""
                lines.append(f"  {r:24} {marks}{tag}")
            return "\n".join(lines)

        labels = self._diary_labels()
        matched = [r for r in DIARY_REGIONS if self._matches(r, query)]
        if not matched:
            return f"No diary region matching '{query}'"
        out = []
        for r in matched:
            out.append(f"=== {r} ===" + ("  COMPLETE" if region_done(r) else ""))
            for t in DIARY_TIERS:
                done = tier_done(r, t)
                tasks = decoded[r][t]
                n_done = sum(tasks)
                n_tot = len(tasks)
                head = f"  {t}: {n_done}/{n_tot}" + ("  ✓" if done else "")
                out.append(head)
                if not done:
                    task_labels = labels.get(r, {}).get(t, [])
                    for i, ok in enumerate(tasks):
                        if ok:
                            continue
                        label = task_labels[i]["task"] if i < len(task_labels) else f"task #{i+1}"
                        out.append(f"    • {label}")
        return "\n".join(out)

    def item_name(self, item_id: int) -> str:
        """Resolve item ID → name. Falls back to 'Item #ID'."""
        self._load_items()
        entry = self._items.get(str(item_id))
        return entry["name"] if entry else f"Item #{item_id}"

    def _quest_id_lookup(self) -> list[int]:
        """Build quest ID list for mapping API array index → quest ID.

        The API returns a dense array in RuneLite Quest enum ordinal order.
        ``quest_order.txt`` stores the varp IDs in that exact ordinal order
        (extracted from RuneLite's Quest.java enum). This is the authoritative
        mapping — using sorted(quests.json keys) is WRONG because quests.json
        may include entries not in the enum (hidden/tutorial) or miss entries
        that are in the enum (seasonal quests).
        """
        if self._quest_order is None:
            with open(QUEST_ORDER_FILE, encoding="utf-8") as f:
                self._quest_order = [int(x) for x in f.read().strip().split(",")]
        return self._quest_order

    def quest_name(self, idx: int) -> str:
        """Resolve quest index (position in API array) → name."""
        self._load_quests()
        quest_ids = self._quest_id_lookup()
        if idx < len(quest_ids):
            qid = str(quest_ids[idx])
            entry = self._quests.get(qid)
            if entry:
                return entry["name"]
        return f"Quest #{idx}"

    @staticmethod
    def _norm(s: str) -> str:
        return s.lower().strip().replace("_", " ").replace("-", " ")

    def _matches(self, name: str, query: str) -> bool:
        """All query words must match somewhere in name."""
        norm_name = self._norm(name)
        for word in self._norm(query).split():
            if word not in norm_name:
                return False
        return True

    def _find_items(self, items: dict, query: str) -> dict:
        return {
            iid: qty for iid, qty in items.items()
            if self._matches(self.item_name(iid), query)
        }

    # ── English query methods ─────────────────────────────────────

    def skill(self, name: str | None = None) -> str:
        """Skill info as English string(s). No arg = all skills."""
        data = self.fetch()
        skills = data["skills"]
        search = None
        if name:
            search = SKILL_ALIASES.get(self._norm(name), name)
            search = search.capitalize()
        lines = []
        for sname in SKILL_ORDER:
            if sname not in skills:
                continue
            s = skills[sname]
            if search and not self._matches(sname, search):
                continue
            lines.append(f"{sname}: Level {s['level']} ({s['xp']:,} XP)")
        if name and not lines:
            return f"No skill matching '{name}'"
        return "\n".join(lines) if lines else "No skill data"

    def inventory(self, query: str | None = None) -> str:
        data = self.fetch()
        return self._format_items(data["inventory"], "Inventory", query)

    def equipment(self, query: str | None = None) -> str:
        data = self.fetch()
        return self._format_items(data["equipment"], "Equipment", query)

    def bank_find(self, query: str) -> str:
        """Alias for bank(query)."""
        return self.bank(query)

    def bank(self, query: str | None = None) -> str:
        """Merged items from bank + inventory + rune pouch + equipment."""
        data = self.fetch()
        merged = dict(data["bank"])
        for src in ("inventory", "rune_pouch", "equipment"):
            for item_id, qty in data[src].items():
                merged[item_id] = merged.get(item_id, 0) + qty
        return self._format_items(merged, "Bank + Inventory", query)

    def seed_vault(self, query: str | None = None) -> str:
        data = self.fetch()
        return self._format_items(data["seed_vault"], "Seed Vault", query)

    def rune_pouch(self) -> str:
        data = self.fetch()
        return self._format_items(data["rune_pouch"], "Rune Pouch")

    def _format_items(
        self, items: dict, title: str, query: str | None = None, limit: int | None = None
    ) -> str:
        if not items:
            return f"{title}: empty"
        if query:
            filtered = self._find_items(items, query)
            if not filtered:
                partial: dict[int, int] = {}
                for word in self._norm(query).split():
                    partial.update(self._find_items(items, word))
                if partial:
                    items = partial
                    title = f"{title} (partial word matches for: '{query}')"
                else:
                    return f"{title}: no items matching '{query}'"
            else:
                items = filtered
                title = f"{title} (matching: '{query}')"
        sorted_items = sorted(items.items(), key=lambda x: x[1], reverse=True)
        lines = [f"{self.item_name(iid)} x{qty}" for iid, qty in sorted_items]
        if limit and len(lines) > limit:
            lines = lines[:limit] + [f"... and {len(lines) - limit} more"]
        result = [f"{title} ({len(items)} items):"]
        result.extend(f"  {line}" for line in lines)
        return "\n".join(result)

    def quest(self, query: str | None = None) -> str:
        """Quest info as English string(s). No arg = summary."""
        data = self.fetch()
        quests = data["quests"]
        if query is None:
            completed = sum(1 for q in quests if q == 2)
            started = sum(1 for q in quests if q == 0)
            total = len(quests)
            return (
                f"Quests: {completed}/{total} completed, {started} started, "
                f"{total - completed - started} not started"
            )
        self._load_quests()
        lines = []
        for idx, status in enumerate(quests):
            qname = self.quest_name(idx)
            if self._matches(qname, query):
                lines.append(f"  {qname}: {QUEST_STATUS.get(status, status)}")
        if not lines:
            return f"No quests matching '{query}'"
        return "Quests matching:\n" + "\n".join(sorted(lines))

    def position(self) -> str:
        """Position as English string with area guess."""
        data = self.fetch()
        pos = data["position"]
        x, y, plane = pos["x"], pos["y"], pos["plane"]
        area = self._guess_area(x, y, plane)
        return f"Position: ({x}, {y}, plane {plane}) — {area}"

    @staticmethod
    def _guess_area(x, y, plane) -> str:
        for (x1, x2, y1, y2), name in AREA_NAMES.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return name
        return "Unknown area"

    def stats(self) -> str:
        data = self.fetch()
        s = data["stats"]
        pos = data["position"]
        return (
            f"HP: {s['hp']}  Prayer: {s['prayer']}  Energy: {s['energy']}  "
            f"World: {s['world']}  Pos: ({pos['x']}, {pos['y']})"
        )

    def total_level(self) -> str:
        data = self.fetch()
        total = sum(s["level"] for s in data["skills"].values())
        return f"Total level: {total}"

    def summary(self) -> str:
        """Full multi-line summary of current account state."""
        data = self.fetch()
        skills = data["skills"]
        total = sum(s["level"] for s in skills.values())
        quests = data["quests"]
        q_done = sum(1 for q in quests if q == 2)
        q_total = len(quests)
        pos = data["position"]
        area = self._guess_area(pos["x"], pos["y"], pos["plane"])
        s = data["stats"]
        lines = [
            f"=== {data['username']} ===",
            f"Total level: {total}  |  Quests: {q_done}/{q_total}  |  "
            f"HP: {s['hp']}  Prayer: {s['prayer']}  Energy: {s['energy']}",
            f"Location: ({pos['x']}, {pos['y']}, plane {pos['plane']}) — {area}",
            f"World: {s['world']}",
            "",
            "Skills (lowest → highest):",
        ]
        sorted_skills = sorted(skills.items(), key=lambda x: x[1]["level"])
        for name, info in sorted_skills:
            lines.append(f"  {name:15} Lv {info['level']:>2}  ({info['xp']:>12,} XP)")
        lines.append("")
        lines.append(f"Inventory ({len(data['inventory'])} items):")
        for item_id, qty in sorted(data["inventory"].items(), key=lambda x: x[1], reverse=True):
            lines.append(f"  {self.item_name(item_id)} x{qty}")
        lines.append("")
        lines.append(f"Equipment ({len(data['equipment'])} items):")
        for item_id, qty in sorted(data["equipment"].items(), key=lambda x: x[1], reverse=True):
            lines.append(f"  {self.item_name(item_id)} x{qty}")
        if data["bank"]:
            lines.append("")
            lines.append(f"Bank: {len(data['bank'])} unique items")
        if data["seed_vault"]:
            lines.append(f"Seed vault: {len(data['seed_vault'])} items")
        lines.append("")
        lines.append(f"Last updated: {data['last_updated']}")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════


def main() -> None:
    if len(sys.argv) < 2:
        cmd = "summary"
    else:
        cmd = sys.argv[1]
    client = GIMClient()
    try:
        if cmd in ("skill", "skills"):
            print(client.skill(sys.argv[2] if len(sys.argv) > 2 else None))
        elif cmd in ("inv", "inventory"):
            print(client.inventory(sys.argv[2] if len(sys.argv) > 2 else None))
        elif cmd in ("equip", "equipment", "gear"):
            print(client.equipment(sys.argv[2] if len(sys.argv) > 2 else None))
        elif cmd == "bank":
            print(client.bank(sys.argv[2] if len(sys.argv) > 2 else None))
        elif cmd in ("seeds", "seed_vault", "seedvault"):
            print(client.seed_vault(sys.argv[2] if len(sys.argv) > 2 else None))
        elif cmd in ("runes", "rune_pouch", "runepouch"):
            print(client.rune_pouch())
        elif cmd in ("quest", "quests"):
            print(client.quest(sys.argv[2] if len(sys.argv) > 2 else None))
        elif cmd in ("diary", "diaries"):
            print(client.diary(sys.argv[2] if len(sys.argv) > 2 else None))
        elif cmd in ("pos", "position", "location", "where"):
            print(client.position())
        elif cmd in ("stats", "status"):
            print(client.stats())
        elif cmd in ("total", "total_level", "tl"):
            print(client.total_level())
        elif cmd in ("summary", "all"):
            print(client.summary())
        elif cmd == "--raw":
            data = client.fetch()
            clean = {k: v for k, v in data.items() if not k.startswith("_")}
            print(json.dumps(clean, indent=2, default=str))
        else:
            print(f"Unknown command: {cmd}")
            print("Commands: skill, inventory, bank, seeds, equipment, quest, diary, position, stats, summary")
            sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
