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
import select
import shutil
import subprocess
import threading
from pathlib import Path

_BUNDLE = Path(__file__).resolve().parent.parent / "dps_calc" / "sidecar.bundle.mjs"

# GIM skill names → calc skill keys
_GIM_SKILL_MAP = {
    "Attack": "atk", "Defence": "def", "Hitpoints": "hp", "Magic": "magic",
    "Prayer": "prayer", "Ranged": "ranged", "Strength": "str",
    "Mining": "mining", "Herblore": "herblore",
}


class DpsError(Exception):
    """A request failed on the sidecar (bad input, unknown item, etc.)."""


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
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()

    # ── process management ───────────────────────────────────────────

    def _spawn(self) -> None:
        self.close()
        if not self._bundle.exists():
            raise DpsError(
                f"Sidecar bundle not found at {self._bundle}. Build it with "
                f"dps_calc/build.sh (requires vendor/osrs-dps-calc — see AGENTS.md)."
            )
        node = shutil.which(self._node)
        if not node:
            raise DpsError(
                f"'{self._node}' not found on PATH. Enter the dev shell "
                f"(direnv/nix develop) — flake.nix provides nodejs_22."
            )
        self._proc = subprocess.Popen(
            [node, str(self._bundle)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            env={**os.environ, "DPS_SIDECAR_IDLE_MS": str(self._idle_ms)},
        )

    def _ensure(self) -> None:
        if self._proc is None or self._proc.poll() is not None:
            self._spawn()

    def close(self) -> None:
        if self._proc is not None:
            try:
                self._proc.kill()
            except Exception:
                pass
            self._proc = None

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
            self._spawn()
        assert self._proc is not None and self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(json.dumps(request) + "\n")
        self._proc.stdin.flush()
        # Wait for the response line with a timeout (TTK distributions on big
        # HP pools can take a few seconds).
        fd = self._proc.stdout.fileno()
        ready, _, _ = select.select([fd], [], [], self._timeout)
        if not ready:
            self.close()
            raise DpsError(f"Sidecar timed out after {self._timeout}s on request type "
                           f"'{request.get('type')}'")
        line = self._proc.stdout.readline()
        if not line:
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
        """Fuzzy equipment search → [{id, name, version, slot, category, speed}]."""
        return self.raw({"type": "lookup_equipment", "query": query, "limit": limit})["matches"]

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

    def dps(self, monster: dict | str, equipment: dict | None = None,
            skills: dict | None = None, prayers: list[str] | None = None,
            potions: list[str] | None = None, buffs: dict | None = None,
            style: str | None = None, spell: str | None = None,
            boosts: dict | None = None, attack_speed: float | None = None,
            name: str | None = None, include: dict | None = None) -> dict:
        """One-call DPS: named equipment, partial skills, named prayers/potions.

        ``monster`` is a MonsterSpec dict or a plain name string
        (``'Abyssal demon'`` or ``'Abyssal demon#Catacombs'``). Returns the
        single result row from calc()."""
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

    def from_gim(self, monster: dict | str, equipment: dict | None = None,
                 skills: dict | None = None, **kw) -> dict:
        """dps() with live combat stats pulled from GIMClient.

        Explicit ``skills={...}`` overrides the live values per-key."""
        from osrs_math import GIMClient
        gim_skills = GIMClient().fetch()["skills"]
        merged = {
            calc_key: gim_skills[gim_name]["level"]
            for gim_name, calc_key in _GIM_SKILL_MAP.items()
            if gim_name in gim_skills
        }
        merged.update(skills or {})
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
