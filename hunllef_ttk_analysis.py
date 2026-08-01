from pathlib import Path
import csv

from osrs_math import GIMClient, xp_for_level
from osrsdps import DpsClient

OUT = Path("hunllef_ttk_results.csv")
PLOT = Path("hunllef_ttk_plot.png")
ARMOUR = ["Crystal helm (perfected)", "Crystal body (attuned)", "Crystal legs (attuned)"]
CURRENT = {"atk": 78, "str": 82, "ranged": 72, "magic": 84, "def": 76, "hp": 81, "prayer": 70}
LOADOUTS = {
    "perfected crystal bow": ("Crystal bow (perfected)", "rapid", "eagle eye"),
    "perfected crystal staff": ("Crystal staff (perfected)", None, "mystic might"),
    "perfected crystal halberd": ("Crystal halberd (perfected)", "jab", "piety"),
}


def calculate(dps, weapon, style, prayer, skills):
    kwargs = dict(
        skills=skills,
        prayers=[prayer],
        equipment=ARMOUR + [weapon],
    )
    if style:
        kwargs["style"] = style
    result = dps.dps("Corrupted Hunllef", **kwargs)
    if result.get("userIssues"):
        raise RuntimeError(f"DPS calculator warning: {result['userIssues']}")
    return result


def main():
    # Confirm the live account is available, but use the snapshot above so the
    # sweep is reproducible and does not change halfway through the run.
    account = GIMClient()
    print(account.skill("attack"))
    dps = DpsClient()
    rows = []
    for loadout, (weapon, style, prayer) in LOADOUTS.items():
        base = calculate(dps, weapon, style, prayer, CURRENT)
        print(f"{loadout}: DPS {base['dps']:.4f}, TTK {base['ttkSeconds']:.3f}s")
        for swept in ("str", "atk", "ranged", "magic"):
            current_ttk = calculate(dps, weapon, style, prayer, CURRENT)["ttkSeconds"]
            for level in range(1, 100):
                skills = CURRENT.copy()
                skills[swept] = level
                result = calculate(dps, weapon, style, prayer, skills)
                rows.append({
                    "loadout": loadout,
                    "swept_stat": swept,
                    "level": level,
                    "total_xp": xp_for_level(level),
                    "dps": result["dps"],
                    "ttk_seconds": result["ttkSeconds"],
                    "ttk_gain_seconds_vs_current": current_ttk - result["ttkSeconds"],
                })

    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    try:
        import matplotlib.pyplot as plt
        from matplotlib.ticker import MaxNLocator
        fig, axes = plt.subplots(2, 2, figsize=(14, 10), sharex=False)
        for ax, swept in zip(axes.flat, ("str", "atk", "ranged", "magic")):
            for loadout in LOADOUTS:
                data = [
                    r for r in rows
                    if r["swept_stat"] == swept
                    and r["loadout"] == loadout
                    and float(r["ttk_gain_seconds_vs_current"]) > 0
                ]
                if data:
                    # Positive cost per second saved is easier to interpret than
                    # XP / (TTK - base TTK), whose denominator is negative.
                    efficiency = [
                        (int(r["total_xp"]) - xp_for_level(CURRENT[swept]))
                        / float(r["ttk_gain_seconds_vs_current"])
                        for r in data
                    ]
                    ax.plot([int(r["level"]) for r in data], efficiency, label=loadout)
            ax.axvline(x=CURRENT[swept], color="grey", linestyle="--", alpha=.6)
            ax.set_title(f"{swept.title()} level sweep")
            ax.set_xlabel(f"{swept.title()} level")
            ax.xaxis.set_major_locator(MaxNLocator(integer=True))
            ax.set_ylabel("Additional XP per second of TTK saved")
            ax.grid(alpha=.25)
            ax.legend(fontsize=8)
        fig.suptitle("Corrupted Hunllef: training cost per second of TTK saved\n(lower is better; dashed line = current level)")
        fig.tight_layout()
        fig.savefig(PLOT, dpi=180)
        print(f"Wrote {OUT} and {PLOT}")
    except ImportError:
        print(f"Wrote {OUT}; install/use matplotlib to generate {PLOT}")


if __name__ == "__main__":
    main()
