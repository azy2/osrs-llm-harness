#!/usr/bin/env python3
"""Calculate banked Prayer XP from the live GIM bank.

Strategy:
  * Wyrmling bones and bones worth at least as much base Prayer XP as
    dragon bones are offered at the Wilderness Chaos Altar.
  * Sun-kissed bones are broken into blessed bone shards.
  * Existing blessed bone shards and shards from Sun-kissed bones are
    sacrificed at the libation bowl using blessed sunfire wine.
  * Remaining bones are buried normally.

Chaos Altar XP is an expected value: 3.5x XP per offering and a 50% chance
not to consume the bone gives 7x base XP per banked bone on average.

Usage:
    python prayer.py
    python prayer.py --json
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from typing import Any

from osrs_math import GIMClient, bone_xp_table, level_for_xp, libation_xp_table


@dataclass(frozen=True)
class PrayerRow:
    item: str
    quantity: int
    method: str
    xp_each: float
    xp: float


@dataclass(frozen=True)
class PrayerResult:
    current_xp: int
    current_level: int
    banked_xp: float
    final_xp: int
    final_level: int
    shards_available: int
    shards_used: int
    sunfire_splinters: int
    splinters_used: int
    splinters_needed_for_all: int
    rows: list[PrayerRow]


def calculate_prayer(items: dict[str, int], current_xp: int) -> PrayerResult:
    """Calculate the strategy's XP from canonical item names and quantities."""
    bury = bone_xp_table("bury")
    chaos = bone_xp_table("chaos_temple", chaos_altar_save=True)
    libation = libation_xp_table(sunfire=True)

    dragon_base_xp = bury["Dragon bones"]
    rows: list[PrayerRow] = []
    shards = items.get("Blessed bone shards", 0)

    # Blessed bones cannot be offered at the Chaos Altar; include any already
    # blessed bones in the shard total. Sun-kissed bones are already blessed.
    for name, quantity in sorted(items.items()):
        if quantity <= 0 or name == "Blessed bone shards":
            continue

        lookup_name = name.removeprefix("Blessed ")
        if name == "Sun-kissed bones" or name.startswith("Blessed "):
            xp_per_bone = libation.get(lookup_name)
            if xp_per_bone is not None:
                shards_per_bone = int(round(xp_per_bone / 6.0))
                shards += quantity * shards_per_bone
            continue

        base_xp = bury.get(name)
        if base_xp is None:
            continue

        use_chaos = name == "Wyrmling bones" or base_xp >= dragon_base_xp
        xp_each = chaos[name] if use_chaos else base_xp
        method = "Chaos Altar (expected)" if use_chaos else "Bury"
        rows.append(PrayerRow(name, quantity, method, xp_each, quantity * xp_each))

    splinters = items.get("Sunfire splinters", 0)
    # A jug consumes two splinters and has 400 shard charges.
    shard_capacity = (splinters // 2) * 400
    shards_used = min(shards, shard_capacity)
    if shards_used:
        rows.append(PrayerRow("Blessed bone shards", shards_used, "Sunfire libation", 6.0, shards_used * 6.0))

    banked_xp = sum(row.xp for row in rows)
    final_xp = current_xp + math.floor(banked_xp)
    return PrayerResult(
        current_xp=current_xp,
        current_level=level_for_xp(current_xp),
        banked_xp=banked_xp,
        final_xp=final_xp,
        final_level=level_for_xp(final_xp),
        shards_available=shards,
        shards_used=shards_used,
        sunfire_splinters=splinters,
        splinters_used=2 * math.ceil(shards_used / 400) if shards_used else 0,
        splinters_needed_for_all=2 * math.ceil(shards / 400) if shards else 0,
        rows=rows,
    )


def live_items(client: GIMClient, data: dict[str, Any]) -> dict[str, int]:
    """Merge relevant live bank, inventory, and equipment quantities by name."""
    result: dict[str, int] = {}
    for container_name in ("bank", "inventory", "equipment"):
        for item_id, quantity in data.get(container_name, {}).items():
            name = client.item_name(item_id)
            if name in ("Blessed bone shards", "Sunfire splinters") or "bones" in name.lower():
                result[name] = result.get(name, 0) + int(quantity)
    return result


def print_result(result: PrayerResult) -> None:
    print("Banked Prayer XP")
    print("=" * 78)
    print(f"Starting: level {result.current_level} ({result.current_xp:,} XP)\n")
    print(f"{'Item':<25} {'Qty':>8}  {'Method':<24} {'XP each':>9} {'Total XP':>11}")
    print("-" * 78)
    for row in result.rows:
        print(f"{row.item:<25} {row.quantity:>8,}  {row.method:<24} {row.xp_each:>9,.1f} {row.xp:>11,.1f}")

    print("-" * 78)
    print(f"Banked XP: {result.banked_xp:,.1f}")
    print(f"Result:    level {result.current_level} -> {result.final_level} "
          f"({result.current_xp:,} -> {result.final_xp:,} XP)")
    print(f"\nLibation: {result.shards_used:,}/{result.shards_available:,} shards, "
          f"using {result.splinters_used:,}/{result.sunfire_splinters:,} sunfire splinters")
    if result.shards_used < result.shards_available:
        missing = result.splinters_needed_for_all - result.sunfire_splinters
        print(f"WARNING: {result.shards_available - result.shards_used:,} shards are not banked XP yet; "
              f"need {missing:,} more sunfire splinters.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args()

    client = GIMClient()
    data = client.fetch()
    result = calculate_prayer(live_items(client, data), int(data["skills"]["Prayer"]["xp"]))

    if args.json:
        print(json.dumps(asdict(result), indent=2))
    else:
        print_result(result)


if __name__ == "__main__":
    main()
