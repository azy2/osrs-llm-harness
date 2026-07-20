"""osrsdps — Python client for the OSRS Wiki DPS calculator (headless sidecar).

Speaks JSON-lines to ``dps_calc/sidecar.bundle.mjs`` (Node), a bundled build of
https://github.com/weirdgloop/osrs-dps-calc pinned to a git rev. Structured
data in, structured DPS data out — full hit distributions, TTK distributions,
NPC→player reverse calc, and Comparator sweeps included.

Quick tour::

    from osrsdps import DpsClient
    dps = DpsClient()

    # Simplest path: named equipment, partial skills, named prayers/potions
    r = dps.dps(
        monster={"name": "Abyssal demon"},
        skills={"atk": 80, "str": 82},
        prayers=["piety"], potions=["super combat"],
        equipment={"weapon": "Abyssal whip", "body": "Fighter torso"},
        buffs={"onSlayerTask": True},
    )
    # → {'name': 'Loadout 1', 'maxHit': 44, 'accuracy': 0.765, 'dps': 7.02,
    #    'ttkSeconds': 23.4, 'attackSpeedTicks': 4, ...}

    # Live account stats from GIMClient
    r = dps.from_gim(monster={"name": "Vorkath"}, equipment={...}, prayers=["piety"])

    # Full power: raw protocol (compare, ttk, reverse, multi-loadout)
    dps.raw({"type": "compare", "axes": {"x": "player_strength_level", "y": "player_dps"},
             "loadouts": [{...}], "monster": {"name": "Abyssal demon"}})

The process is spawned lazily and kept alive across calls. Build the bundle
with ``dps_calc/build.sh`` (needs the vendored repo — see AGENTS.md).
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from ._platform import DpsError, make_channel

_BUNDLE = Path(__file__).resolve().parent.parent / "dps_calc" / "sidecar.bundle.mjs"

# GIM skill names → calc skill keys
_GIM_SKILL_MAP = {
    "Attack": "atk", "Defence": "def", "Hitpoints": "hp", "Magic": "magic",
    "Prayer": "prayer", "Ranged": "ranged", "Strength": "str",
    "Mining": "mining", "Herblore": "herblore",
}

# ``DpsError`` and the OS-specific transport live in ._platform; re-exported here
# so ``from osrsdps import DpsError`` and the public API are unchanged.
__all__ = ["DpsClient", "DpsError"]


class DpsClient:
    """Persistent JSON-lines client for the DPS-calc sidecar.

    Spawns ``node sidecar.bundle.mjs`` lazily on first request and keeps it
    alive. Thread-safe (requests are serialized). Restart-on-crash is
    automatic: a broken pipe respawns the process once before raising.
    """

    def __init__(self, bundle: str | os.PathLike | None = None, node: str = "node",
                 timeout: float = 120.0, idle_ms: int = 600_000,
                 persistent: bool = True):
        """
        ``idle_ms``: sidecar self-terminates after this many ms without a
        request (0 = never). Bounds process lifetime when the parent lingers.
        ``persistent=False``: spawn a fresh sidecar per request and kill it
        immediately after (~130ms overhead per call) — for one-off questions
        where you don't want anything left running.
        """
        self._bundle = Path(bundle) if bundle else _BUNDLE
        self._node = node
        self._timeout = timeout
        self._idle_ms = idle_ms
        self._persistent = persistent
        # All OS-specific process I/O (spawn/send/read-with-timeout/kill) lives
        # behind this channel; DpsClient itself contains no platform branching.
        self._channel = make_channel(self._bundle, self._node, self._idle_ms)
        self._lock = threading.Lock()

    # ── process management ───────────────────────────────────────────

    @property
    def _proc(self):
        """The underlying sidecar process, or ``None``. Real process I/O goes
        through ``self._channel``; this is kept for introspection/tests."""
        return self._channel._proc

    def _spawn(self) -> None:
        self._channel.spawn()

    def _ensure(self) -> None:
        if not self._channel.is_alive():
            self._channel.spawn()

    def close(self) -> None:
        self._channel.kill()

    def __enter__(self) -> "DpsClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self):  # pragma: no cover
        self.close()

    # ── wire protocol ────────────────────────────────────────────────

    def _roundtrip(self, request: dict) -> dict:
        if self._persistent:
            self._ensure()
        else:
            self._channel.spawn()
        self._channel.send(request)
        # Wait for the response line with a timeout (TTK distributions on big
        # HP pools can take a few seconds).
        try:
            line = self._channel.read_line(self._timeout)
        except TimeoutError:
            self.close()
            raise DpsError(f"Sidecar timed out after {self._timeout}s on request type "
                           f"'{request.get('type')}'")
        if line is None:
            raise DpsError("Sidecar closed stdout unexpectedly")
        resp = json.loads(line)
        if not resp.get("ok"):
            raise DpsError(resp.get("error", "unknown sidecar error"))
        return resp["result"]

    def raw(self, request: dict) -> dict:
        """Send a raw sidecar request. Full power: any request type the
        sidecar supports ('calc', 'reverse', 'ttk', 'compare', lookups).

        Retries once on a dead process (stale bundle, OOM kill, idle
        timeout). With ``persistent=False`` each call is a fresh,
        immediately-killed sidecar."""
        with self._lock:
            if not self._persistent:
                try:
                    return self._roundtrip(request)
                finally:
                    self.close()
            try:
                return self._roundtrip(request)
            except (BrokenPipeError, DpsError) as e:
                if isinstance(e, DpsError) and "closed stdout" not in str(e):
                    raise
                # Process died (crash, idle timeout) — respawn once and retry.
                self._spawn()
                return self._roundtrip(request)

    # ── protocol wrappers ────────────────────────────────────────────

    def ping(self) -> dict:
        return self.raw({"type": "ping"})

    def lookup_equipment(self, query: str, limit: int = 15) -> list[dict]:
        """Ranked equipment search.

        Each match includes its exact ``id``, display name, machine ``version``,
        canonical slot, and a ready-to-use ``input={'id': ...}`` spec. Fuzzy
        matching is used when no substring matches.
        """
        return self.raw({"type": "lookup_equipment", "query": query, "limit": limit})["matches"]

    def resolve_equipment(self, equipment: dict | list, style: str | None = None) -> dict:
        """Resolve/correct a loadout without running a DPS calculation.

        ``equipment`` may be the traditional slot mapping or simply a list of
        item names/IDs (slots are inferred). The result exposes exact IDs,
        versions, canonical slots, the selected/default style, and available
        styles. Human slot aliases such as ``amulet``, ``torso``, and ``chaps``
        are accepted.
        """
        request = {"type": "resolve_equipment", "equipment": equipment}
        if style:
            request["style"] = style
        return self.raw(request)

    def lookup_monster(self, query: str, limit: int = 15) -> list[dict]:
        """Fuzzy monster search → [{id, name, version, combat, attributes}]."""
        return self.raw({"type": "lookup_monster", "query": query, "limit": limit})["matches"]

    def calc(self, loadouts: dict | list[dict], monster: dict,
             calc_opts: dict | None = None, include: dict | None = None) -> dict:
        """Player-vs-NPC calc. ``loadouts`` is one PlayerSpec dict or a list.

        Returns {'monster': {...}, 'results': [{name, maxHit, expectedHit,
        maxAttackRoll, npcDefRoll, accuracy, dps, ttkSeconds, attackSpeedTicks,
        userIssues, spec?}]}. Pass include={'details': True, 'hitDist': True}
        for the audit trail / hit distribution."""
        return self.raw({
            "type": "calc",
            "loadouts": [loadouts] if isinstance(loadouts, dict) else loadouts,
            "monster": monster,
            "calcOpts": calc_opts or {},
            "include": include or {},
        })

    def reverse(self, loadouts: dict | list[dict], monster: dict,
                include: dict | None = None) -> dict:
        """NPC-vs-player calc (incoming damage). Same shape as calc()."""
        return self.raw({
            "type": "reverse",
            "loadouts": [loadouts] if isinstance(loadouts, dict) else loadouts,
            "monster": monster,
            "include": include or {},
        })

    def ttk(self, loadouts: dict | list[dict], monster: dict) -> dict:
        """Time-to-kill distribution (seconds → probability)."""
        return self.raw({
            "type": "ttk",
            "loadouts": [loadouts] if isinstance(loadouts, dict) else loadouts,
            "monster": monster,
        })

    def compare(self, x: str, y: str, loadouts: dict | list[dict], monster: dict) -> dict:
        """Comparator sweep. Axes are enum names, e.g.
        x='player_strength_level', y='player_dps' (see sidecar docs)."""
        return self.raw({
            "type": "compare",
            "axes": {"x": x, "y": y},
            "loadouts": [loadouts] if isinstance(loadouts, dict) else loadouts,
            "monster": monster,
        })

    # ── sugar ────────────────────────────────────────────────────────

    def dps(self, monster: dict | str, equipment: dict | list | None = None,
            skills: dict | None = None, prayers: list[str] | None = None,
            potions: list[str] | None = None, buffs: dict | None = None,
            style: str | None = None, spell: str | None = None,
            boosts: dict | None = None, attack_speed: float | None = None,
            name: str | None = None, include: dict | None = None) -> dict:
        """One-call DPS: named equipment, partial skills, named prayers/potions.

        ``monster`` is a MonsterSpec dict or a plain name string
        (``'Abyssal demon'`` or ``'Abyssal demon#Catacombs'``). ``equipment``
        can be a slot mapping or a list of names/IDs with slots inferred.
        The result includes ``resolvedEquipment`` and ``combatStyle`` so the
        exact interpretation is always inspectable. Standard ranged weapons
        default to Rapid; pass ``style=`` to override. Returns one result row.
        """
        spec: dict = {}
        if name: spec["name"] = name
        if skills: spec["skills"] = skills
        if prayers: spec["prayers"] = prayers
        if potions: spec["potions"] = potions
        if buffs: spec["buffs"] = buffs
        if style: spec["style"] = style
        if spell: spec["spell"] = spell
        if boosts: spec["boosts"] = boosts
        if attack_speed is not None: spec["attackSpeed"] = attack_speed
        if equipment: spec["equipment"] = equipment
        resp = self.calc(spec, _monster_spec(monster), include=include)
        return resp["results"][0]

    def equipment_from_gim(self) -> dict:
        """Return the live worn gear as an exact, DPS-ready slot mapping.

        GIM item IDs are resolved directly against the calculator data, avoiding
        all display-name/version ambiguity. The tracker updates when equipment
        changes are synced by the RuneLite plugin.
        """
        from osrs_math import GIMClient
        gim = GIMClient()
        data = gim.fetch()
        ids = [{"id": item_id, "name": gim.item_name(item_id)}
               for item_id in data["equipment"]]
        resolved = self.resolve_equipment(ids)["equipment"]
        return {slot: {"id": item["id"]} for slot, item in resolved.items()}

    def from_gim(self, monster: dict | str, equipment: dict | list | None = None,
                 skills: dict | None = None, use_equipped: bool | None = None,
                 **kw) -> dict:
        """dps() grounded in live GIM combat stats and, by default, worn gear.

        When ``equipment`` is omitted, exact worn item IDs are loaded from GIM.
        Supplying ``equipment`` preserves the old empty-loadout behavior unless
        ``use_equipped=True``; with a slot mapping and ``use_equipped=True``,
        those items override the corresponding worn slots. Set
        ``use_equipped=False`` to calculate an intentionally empty loadout.
        Explicit ``skills={...}`` overrides live values per key.
        """
        from osrs_math import GIMClient
        gim = GIMClient()
        data = gim.fetch()
        gim_skills = data["skills"]
        merged = {
            calc_key: gim_skills[gim_name]["level"]
            for gim_name, calc_key in _GIM_SKILL_MAP.items()
            if gim_name in gim_skills
        }
        merged.update(skills or {})

        if use_equipped is None:
            use_equipped = equipment is None
        if use_equipped:
            worn_ids = [{"id": item_id, "name": gim.item_name(item_id)}
                        for item_id in data["equipment"]]
            worn = self.resolve_equipment(worn_ids)["equipment"]
            resolved_equipment: dict | list = {
                slot: {"id": item["id"]} for slot, item in worn.items()
            }
            if equipment is not None:
                if not isinstance(equipment, dict):
                    raise ValueError("equipment must be a slot mapping when use_equipped=True")
                resolved_equipment.update(equipment)
            equipment = resolved_equipment
        return self.dps(monster, equipment=equipment, skills=merged, **kw)

    @staticmethod
    def summary(result: dict) -> str:
        """One-line human-readable summary of a calc result row."""
        parts = [
            f"max hit {result['maxHit']}",
            f"accuracy {result['accuracy'] * 100:.1f}%",
            f"DPS {result['dps']:.2f}",
            f"ttk {result['ttkSeconds']:.1f}s",
        ]
        if result.get("spec"):
            parts.append(f"spec max {result['spec']['maxHit']}")
        issues = result.get("userIssues") or []
        if issues:
            parts.append(f"⚠ {len(issues)} issue(s): " + "; ".join(i["message"] for i in issues))
        return " | ".join(parts)


def _monster_spec(monster: dict | str) -> dict:
    """'Abyssal demon' → {name}; 'Abyssal demon#Catacombs' → {name, version}."""
    if isinstance(monster, dict):
        return monster
    if "#" in monster:
        name, version = monster.split("#", 1)
        return {"name": name.strip(), "version": version.strip()}
    return {"name": monster}
