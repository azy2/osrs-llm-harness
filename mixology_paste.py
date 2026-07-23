#!/usr/bin/env python3
"""Show Mastering Mixology paste banked in non-reserved herbs."""

from collections import Counter, defaultdict
from math import ceil

from osrs_math import GIMClient

# Clean and grimy versions are counted together. Reserved herbs are omitted.
# Values are paste received per herb.
HERBS = {
    "Guam leaf": ("Mox", 10),
    "Marrentill": ("Mox", 13),
    "Tarromin": ("Mox", 15),
    "Harralander": ("Mox", 20),
    "Avantoe": ("Lye", 30),
    "Huasca": ("Aga", 20),
    "Lantadyme": ("Aga", 40),
    "Dwarf weed": ("Aga", 42),
}

TARGETS = {
    "Mox": 21_800,
    "Lye": 20_250,
    "Aga": 13_800,
}

# Herbs being farmed to cover each paste deficit. Multiple herbs for one paste
# type are alternatives: any mixture whose paste adds up to the deficit works.
FARMING_HERBS = {
    "Mox": ("Harralander",),
    "Lye": ("Avantoe",),
    "Aga": ("Lantadyme", "Dwarf weed"),
}

RESERVED = (
    "ranarrs, irits, kwuarms, cadantines, toadflax, "
    "snapdragons, and torstols"
)


def normalise_herb_name(item_name: str) -> str:
    """Return a clean-style herb name for clean or grimy items."""
    name = item_name.removeprefix("Grimy ")
    if name == "guam leaf":
        return "Guam leaf"
    return name.capitalize()


def main() -> None:
    client = GIMClient()
    data = client.fetch()

    owned: Counter[str] = Counter()
    for container in ("bank", "inventory", "equipment"):
        for item_id, quantity in data[container].items():
            herb = normalise_herb_name(client.item_name(item_id))
            if herb in HERBS:
                owned[herb] += quantity

    totals: defaultdict[str, int] = defaultdict(int)

    print(f"Mastering Mixology paste for {data['username']}")
    print(f"Reserved herbs: {RESERVED}\n")

    for paste_type in TARGETS:
        print(f"{paste_type}:")
        for herb, (herb_paste_type, paste_per_herb) in HERBS.items():
            if herb_paste_type != paste_type:
                continue
            quantity = owned[herb]
            paste = quantity * paste_per_herb
            totals[paste_type] += paste
            print(
                f"  {herb:<12} {quantity:>5,} × {paste_per_herb:>2}"
                f" = {paste:>6,} paste"
            )
        print(f"  {'Banked':<20} = {totals[paste_type]:>6,} paste\n")

    print("Summary:")
    print(f"{'Paste':<6} {'Banked':>10} {'Target':>10} {'Remaining':>11}")
    for paste_type, target in TARGETS.items():
        banked = totals[paste_type]
        remaining = max(0, target - banked)
        print(f"{paste_type:<6} {banked:>10,} {target:>10,} {remaining:>11,}")

    print("\nHerbs needed to cover the remaining paste:")
    for paste_type, herbs in FARMING_HERBS.items():
        paste_needed = max(0, TARGETS[paste_type] - totals[paste_type])
        suffix = " (choose either or mix them)" if len(herbs) > 1 else ""
        print(f"{paste_type}: {paste_needed:,} paste needed{suffix}")
        for herb in herbs:
            paste_per_herb = HERBS[herb][1]
            herbs_needed = ceil(paste_needed / paste_per_herb)
            print(
                f"  {herb:<12} {herbs_needed:>5,} herbs"
                f" at {paste_per_herb} paste each"
            )


if __name__ == "__main__":
    main()
