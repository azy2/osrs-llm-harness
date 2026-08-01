#!/usr/bin/env python3
"""Monte Carlo prayer-use simulation for a complete Fight Caves run.

The loadout and stats come from the live GIM account. DPS is calculated by the
local OSRS Wiki DPS calculator. Mystic Might affects DPS but is assumed to be
perfectly flicked, so only the overhead prayer contributes to prayer drain.
"""

from __future__ import annotations

import argparse
import math
from collections import Counter

import numpy as np

from osrsdps import DpsClient
from osrs_math import GIMClient

WAVE_MONSTERS = ("Tz-Kih", "Tz-Kek#Level 45", "Tok-Xil", "Yt-MejKot", "Ket-Zek")
MONSTERS = WAVE_MONSTERS + ("TzTok-Jad",)
# Verified current non-leg-slot bonus: Ardougne cloak 3 (+5) + glory (+3).
BASE_PRAYER_BONUS = 8
RESTORE_PER_DOSE = 23  # At 63 Prayer without a holy wrench.
WRENCH_RESTORE_PER_DOSE = 25  # 8 + floor(63 * 27%).


def waves() -> list[list[str]]:
    """Generate the standard binary Fight Cave wave composition."""
    result: list[list[str]] = []
    for monster in WAVE_MONSTERS:
        previous = list(result)
        result.append([monster])
        result.extend([wave + [monster] for wave in previous])
        result.append([monster, monster])
    return result[:62]


def dps_profiles(legs: str) -> dict[str, dict[str, float]]:
    client = DpsClient()
    profiles = {}
    for monster in MONSTERS:
        result = client.from_gim(
            monster,
            equipment={"legs": legs},
            use_equipped=True,
            prayers=["Mystic Might"],
            spell="Water Wave",
            style="autocast",
        )
        if result["userIssues"]:
            raise RuntimeError(f"DPS calculator issue for {monster}: {result['userIssues']}")
        profiles[monster] = {
            "accuracy": result["accuracy"],
            "max_hit": result["maxHit"],
            "attack_seconds": result["attackSpeedTicks"] * 0.6,
            "dps": result["dps"],
            "ttk": result["ttkSeconds"],
        }
    return profiles


def sample_kill_seconds(
    rng: np.random.Generator, profile: dict[str, float], hp: int, trials: int
) -> np.ndarray:
    """Sample attacks until death using calculator accuracy and max hit."""
    remaining = np.full(trials, hp, dtype=np.int16)
    attacks = np.zeros(trials, dtype=np.int16)
    alive = remaining > 0
    while np.any(alive):
        n = int(np.sum(alive))
        hits = rng.random(n) < profile["accuracy"]
        damage = rng.integers(0, int(profile["max_hit"]) + 1, size=n) * hits
        remaining[alive] -= damage.astype(np.int16)
        attacks[alive] += 1
        alive = remaining > 0
    return attacks * profile["attack_seconds"]


def simulate(legs: str, leg_prayer: int, trials: int, seed: int) -> dict:
    profiles = dps_profiles(legs)
    rng = np.random.default_rng(seed)
    hp = {"Tz-Kih": 10, "Tz-Kek#Level 45": 20, "Tok-Xil": 40,
          "Yt-MejKot": 80, "Ket-Zek": 160, "TzTok-Jad": 250}

    # Reuse independent kill samples for every occurrence of each NPC.
    samples = {
        monster: [sample_kill_seconds(rng, profiles[monster], hp[monster], trials)
                  for _ in range(sum(w.count(monster) for w in waves()))]
        for monster in WAVE_MONSTERS
    }
    used = Counter()
    overhead_seconds = np.zeros(trials)
    total_seconds = np.zeros(trials)
    for wave_number, wave in enumerate(waves(), 1):
        wave_seconds = np.zeros(trials)
        protected_seconds = np.zeros(trials)
        for monster in wave:
            duration = samples[monster][used[monster]]
            used[monster] += 1
            wave_seconds += duration
            # Waves 1-30: overhead only while a ranger/meleer is being killed.
            if wave_number <= 30 and monster in {"Tok-Xil", "Yt-MejKot"}:
                protected_seconds += duration
        total_seconds += wave_seconds
        overhead_seconds += wave_seconds if wave_number >= 31 else protected_seconds

    # Wave 63: pray throughout Jad. Healers and their healing are intentionally ignored.
    jad_seconds = sample_kill_seconds(rng, profiles["TzTok-Jad"], hp["TzTok-Jad"], trials)
    total_seconds += jad_seconds
    overhead_seconds += jad_seconds

    prayer_bonus = BASE_PRAYER_BONUS + leg_prayer
    resistance = 60 + 2 * prayer_bonus
    # Protection prayers have drain effect 12 per tick (1 point per 5 ticks at +0).
    prayer_used = overhead_seconds / (0.6 * resistance / 12)
    doses = np.maximum(0, np.ceil((prayer_used - 63) / RESTORE_PER_DOSE)).astype(int)
    potions = np.ceil(doses / 4).astype(int)
    wrench_doses = np.maximum(
        0, np.ceil((prayer_used - 63) / WRENCH_RESTORE_PER_DOSE)
    ).astype(int)
    wrench_potions = np.ceil(wrench_doses / 4).astype(int)
    return {
        "legs": legs,
        "prayer_bonus": prayer_bonus,
        "profiles": profiles,
        "total_seconds": total_seconds,
        "overhead_seconds": overhead_seconds,
        "prayer_used": prayer_used,
        "doses": doses,
        "potions": potions,
        "wrench_doses": wrench_doses,
        "wrench_potions": wrench_potions,
    }


def report(result: dict) -> None:
    q = lambda values, p: float(np.quantile(values, p))
    print(f"\n{result['legs']} (total Prayer bonus +{result['prayer_bonus']})")
    print("  NPC DPS / expected TTK:")
    for monster, p in result["profiles"].items():
        print(f"    {monster:18} {p['dps']:.3f} DPS, {p['ttk']:.2f}s")
    print(f"  Mean full-run combat time: {np.mean(result['total_seconds']) / 60:.2f} min")
    print(f"  Mean overhead-active time:  {np.mean(result['overhead_seconds']) / 60:.2f} min")
    print(f"  Prayer used mean / p95 / p99: {np.mean(result['prayer_used']):.1f} / "
          f"{q(result['prayer_used'], .95):.1f} / {q(result['prayer_used'], .99):.1f}")
    print(f"  Restore doses mean / p95 / p99: {np.mean(result['doses']):.2f} / "
          f"{math.ceil(q(result['doses'], .95))} / {math.ceil(q(result['doses'], .99))}")
    print(f"  4-dose potions mean / p95 / p99: {np.mean(result['potions']):.2f} / "
          f"{math.ceil(q(result['potions'], .95))} / {math.ceil(q(result['potions'], .99))}")
    print("  Potion distribution: " + ", ".join(
        f"{n}={np.mean(result['potions'] == n):.1%}" for n in sorted(set(result['potions']))))
    print(f"  WITH WRENCH — doses mean / p95 / p99: {np.mean(result['wrench_doses']):.2f} / "
          f"{math.ceil(q(result['wrench_doses'], .95))} / "
          f"{math.ceil(q(result['wrench_doses'], .99))}")
    print(f"  WITH WRENCH — potions mean / p95 / p99: {np.mean(result['wrench_potions']):.2f} / "
          f"{math.ceil(q(result['wrench_potions'], .95))} / "
          f"{math.ceil(q(result['wrench_potions'], .99))}")
    print("  Wrench potion distribution: " + ", ".join(
        f"{n}={np.mean(result['wrench_potions'] == n):.1%}"
        for n in sorted(set(result['wrench_potions']))))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=20260723)
    args = parser.parse_args()
    # Fail early if account credentials/live state are unavailable; DpsClient.from_gim
    # performs its own fetch as well.
    prayer = GIMClient().fetch()["skills"]["Prayer"]["level"]
    if prayer != 63:
        raise RuntimeError(f"Restore constant needs updating: live Prayer is {prayer}, expected 63")
    for result in (
        simulate("Mystic robe bottom", 0, args.trials, args.seed),
        simulate("Monk's robe", 5, args.trials, args.seed),
    ):
        report(result)


if __name__ == "__main__":
    main()
