"""``python -m osrs_math`` CLI — thin wrappers over the library functions.

Commands map directly to library functions; no business logic lives here.
All commands output plain text or JSON.
"""

from __future__ import annotations

import argparse
import json
from typing import Any


# ═══════════════════════════════════════════════════════════════════
# Argument helpers
# ═══════════════════════════════════════════════════════════════════


def _frac(s: str) -> float:
    """Parse '1/512' or '1/1,024' or '0.00195' or '5' into a float.

    Thousands separators are stripped, matching the comma-containing display
    strings the wiki (and this library's own output) produces.
    """
    s = s.strip().replace(",", "")
    if "/" in s:
        num, den = s.split("/", 1)
        return float(num) / float(den)
    return float(s)


def _int(s: str) -> int:
    return int(s.replace(",", ""))


def _print(obj: Any) -> None:
    """Print a result: dataclasses/dicts as JSON, else str."""
    if hasattr(obj, "summary") and callable(obj.summary):
        print(obj.summary())
        return
    if isinstance(obj, (dict, list)):
        print(json.dumps(obj, indent=2, default=str))
        return
    print(obj)


# ═══════════════════════════════════════════════════════════════════
# Subcommand implementations
# ═══════════════════════════════════════════════════════════════════


def cmd_chance(args) -> None:
    from . import at_least_one
    p = _frac(args.prob)
    n = _int(args.kills)
    res = at_least_one(n, p)
    print(f"P(>=1 in {n} kills) at {args.prob} = {res:.4%}")
    print(f"  Expected drops: {n * p:.2f}")


def cmd_kills(args) -> None:
    from . import expected_trials, median_trials, trials_for_confidence
    p = _frac(args.prob)
    if args.median:
        print(median_trials(p))
        return
    if args.conf is not None:
        print(trials_for_confidence(p, args.conf))
        return
    print(f"Drop rate: {args.prob} = {p:.6%}")
    print(f"Expected (mean): {expected_trials(p):,.0f} kills")
    print(f"Median (50%):    {median_trials(p):,} kills")
    print(f"95% confident:   {trials_for_confidence(p, 0.95):,} kills")
    print(f"99% confident:   {trials_for_confidence(p, 0.99):,} kills")


def cmd_dry(args) -> None:
    from . import dry_streak_prob, unlucky_percentile
    p = _frac(args.prob)
    k = _int(args.kills)
    prob = dry_streak_prob(k, p)
    pct = unlucky_percentile(k, p)
    print(f"P(going {k} dry at {args.prob}) = {prob:.4%}")
    print(f"You're at the {pct:.2f} percentile (drier than {pct:.2f}% of players)")
    if pct > 95:
        print("  → Genuinely unlucky (>95th percentile)")
    elif pct > 50:
        print("  → Below average luck")


def cmd_count(args) -> None:
    from . import chance_of_count
    p = _frac(args.prob)
    target = _int(args.target)
    kills = _int(args.kills)
    at_least = chance_of_count(target, kills, p, at_least=True)
    exactly = chance_of_count(target, kills, p, at_least=False)
    print(f"P(>={target} in {kills} kills at {args.prob}) = {at_least:.4%}")
    print(f"P(={target} exactly)                = {exactly:.4%}")


def cmd_set(args) -> None:
    from . import (
        coupon_collector_expected,
        coupon_collector_quantile,
        with_dup_protection_expected,
        with_dup_protection_quantile,
    )
    n = _int(args.num_items)
    rate = _frac(args.rate)
    if args.dup_protection:
        expected = with_dup_protection_expected(n, rate)
        median = with_dup_protection_quantile(n, rate, 0.5)
        conf95 = with_dup_protection_quantile(n, rate, 0.95)
        model = "with duplicate protection"
    else:
        expected = coupon_collector_expected(n, rate)
        median = coupon_collector_quantile(n, rate, 0.5)
        conf95 = coupon_collector_quantile(n, rate, 0.95)
        model = "no protection (uniform coupon collector)"
    if args.median:
        print(median)
        return
    if args.conf is not None:
        if args.dup_protection:
            print(with_dup_protection_quantile(n, rate, args.conf))
        else:
            print(coupon_collector_quantile(n, rate, args.conf))
        return
    print(f"Collect all {n} uniques at {args.rate} each ({model}):")
    print(f"  Expected: {expected:,.0f} trials")
    print(f"  Median:   {median:,} trials")
    print(f"  95% conf: {conf95:,} trials")


def cmd_set_compare(args) -> None:
    from . import compare_protection_models
    n = _int(args.num_items)
    rate = _frac(args.rate)
    d = compare_protection_models(n, rate)
    print(d["summary"])


def cmd_xp(args) -> None:
    from . import xp_for_level, format_xp
    lvl = _int(args.level)
    print(f"Level {lvl}: {format_xp(xp_for_level(lvl))} XP")


def cmd_level(args) -> None:
    from . import level_for_xp, xp_for_level, format_xp
    xp = _int(args.xp)
    lvl = level_for_xp(xp)
    print(f"{format_xp(xp)} XP = Level {lvl}")
    if lvl < 99:
        nxt = xp_for_level(lvl + 1)
        print(f"Next level at {format_xp(nxt)} XP (remaining: {format_xp(nxt - xp)})")


def cmd_to(args) -> None:
    from . import xp_between, format_xp
    a = _int(args.from_level)
    b = _int(args.to_level)
    print(f"Level {a} → {b}: {format_xp(xp_between(a, b))} XP")


def cmd_time(args) -> None:
    from . import plan
    a = _int(args.from_level)
    b = _int(args.to_level)
    rate = float(args.xp_per_hour)
    p = plan(a, b, rate)
    print(p["summary"])


def cmd_progress(args) -> None:
    from . import xp_progress
    xp = _int(args.xp)
    target = _int(args.target_level)
    _print(xp_progress(xp, target))


def cmd_yield(args) -> None:
    from . import yield_from_lives, chance_to_save
    low = _int(args.low)
    high = _int(args.high)
    level = _int(args.level)
    lives = _int(args.lives)
    item_bonus = 0.1 if args.secateurs else 0.0
    # The flat +10/13/17/25 bonus to chance-to-save is specific to the
    # Kandarin achievement diary (other diaries don't apply to farming save).
    flat = 0
    if args.kandarin == "easy":
        flat = 10
    elif args.kandarin == "medium":
        flat = 13
    elif args.kandarin == "hard":
        flat = 17
    elif args.kandarin == "elite":
        flat = 25
    save = chance_to_save(low, high, level, item_bonus=item_bonus, flat_bonus=flat)
    y = yield_from_lives(low, high, level, lives, item_bonus=item_bonus, flat_bonus=flat)
    print(f"Chance to save: {save:.4%}")
    print(f"Expected yield ({lives} lives): {y:.2f}")


def cmd_drops(args) -> None:
    """Expected drops & GP from a monster's drop table."""
    from osrswiki import Wiki
    from .drops import drop_summary
    wiki = Wiki()
    drops = wiki.drops(args.page, section=args.section)
    if not drops:
        print(f"No drops found on '{args.page}'")
        return
    rolls = _int(args.rolls) if args.rolls else None
    pf = "high_alch" if args.high_alch else "price"
    print(drop_summary(drops, kills=_int(args.kills), rolls_per_kill=rolls, price_field=pf))


def cmd_banked_prayer(args) -> None:
    from osrswiki import Wiki
    from .banking import banked_xp_from_drops, bone_xp_table
    wiki = Wiki()
    drops = wiki.drops(args.page, section=args.section)
    if not drops:
        print(f"No drops found on '{args.page}'")
        return
    table = bone_xp_table(args.method, chaos_altar_save=args.save)
    rolls = _int(args.rolls) if args.rolls else None
    result = banked_xp_from_drops(
        drops, table, kills=_int(args.kills), rolls_per_kill=rolls
    )
    print(f"Banked prayer XP from {args.kills} kills of {args.page}:")
    print(f"  Total XP: {result['total_xp']:,.0f} → Level {result.get('level_reached', '?')}")
    print(f"  By item:")
    for name, info in sorted(result["by_item"].items(), key=lambda x: x[1]["xp"], reverse=True):
        print(f"    {name}: {info['qty']:.1f} × → {info['xp']:,.0f} XP")
    if result["unmatched"]:
        print(f"  Unmatched (no XP entry): {', '.join(result['unmatched'])}")


def cmd_diary(args) -> None:
    from .groupiron import GIMClient
    c = GIMClient()
    print(c.diary(args.region))


# ═══════════════════════════════════════════════════════════════════
# Parser
# ═══════════════════════════════════════════════════════════════════


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="osrs_math", description="OSRS math CLI")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("chance", help="P(>=1 in N kills)")
    sp.add_argument("prob", help="drop rate, e.g. 1/512")
    sp.add_argument("kills", help="number of kills")
    sp.set_defaults(func=cmd_chance)

    sp = sub.add_parser("kills", help="expected/median/confidence kills for 1")
    sp.add_argument("prob", help="drop rate, e.g. 1/512")
    sp.add_argument("--median", action="store_true", help="print only the median")
    sp.add_argument("--conf", type=float, default=None, help="print kills for this confidence")
    sp.set_defaults(func=cmd_kills)

    sp = sub.add_parser("dry", help="dry streak odds")
    sp.add_argument("prob", help="drop rate")
    sp.add_argument("kills", help="kills gone dry")
    sp.set_defaults(func=cmd_dry)

    sp = sub.add_parser("count", help="P(>=N items in K kills)")
    sp.add_argument("target", help="target count")
    sp.add_argument("prob", help="drop rate")
    sp.add_argument("kills", help="number of kills")
    sp.set_defaults(func=cmd_count)

    sp = sub.add_parser("set", help="coupon collector / set completion")
    sp.add_argument("num_items", help="number of uniques")
    sp.add_argument("rate", help="per-trial chance of ANY unique (uniform model); "
                                 "with --dup-protection, per-trial rate of the next unique")
    sp.add_argument("--dup-protection", action="store_true")
    sp.add_argument("--median", action="store_true", help="print only the median")
    sp.add_argument("--conf", type=float, default=None, help="print kills for this confidence")
    sp.set_defaults(func=cmd_set)

    sp = sub.add_parser("set-compare", help="how much dup protection helps")
    sp.add_argument("num_items")
    sp.add_argument("rate")
    sp.set_defaults(func=cmd_set_compare)

    sp = sub.add_parser("xp", help="XP for a level")
    sp.add_argument("level")
    sp.set_defaults(func=cmd_xp)

    sp = sub.add_parser("level", help="level at an XP amount")
    sp.add_argument("xp")
    sp.set_defaults(func=cmd_level)

    sp = sub.add_parser("to", help="XP between two levels")
    sp.add_argument("from_level")
    sp.add_argument("to_level")
    sp.set_defaults(func=cmd_to)

    sp = sub.add_parser("time", help="hours to level at a rate")
    sp.add_argument("from_level")
    sp.add_argument("to_level")
    sp.add_argument("xp_per_hour")
    sp.set_defaults(func=cmd_time)

    sp = sub.add_parser("progress", help="progress report")
    sp.add_argument("xp")
    sp.add_argument("target_level")
    sp.set_defaults(func=cmd_progress)

    sp = sub.add_parser("yield", help="farming yield (Jagex interpolation)")
    sp.add_argument("low", help="low CTS numerator")
    sp.add_argument("high", help="high CTS numerator")
    sp.add_argument("level", help="farming level")
    sp.add_argument("--lives", default="3")
    sp.add_argument("--secateurs", action="store_true", help="magic secateurs (+10%%)")
    sp.add_argument("--kandarin", choices=["easy", "medium", "hard", "elite"], default=None,
                    help="Kandarin diary tier (farming save flat bonus: +10/13/17/25; Kandarin only)")
    sp.set_defaults(func=cmd_yield)

    sp = sub.add_parser("drops", help="expected drops & GP from a monster's drop table")
    sp.add_argument("page", help="wiki page with a drop table")
    sp.add_argument("-s", "--section", default=None)
    sp.add_argument("--kills", default="1")
    sp.add_argument("--rolls", default=None,
                    help="rolls per kill (default: each entry's own rolls field)")
    sp.add_argument("--high-alch", action="store_true",
                    help="use high-alch value instead of GE price")
    sp.set_defaults(func=cmd_drops)

    sp = sub.add_parser("banked-prayer", help="banked prayer XP from a drop table")
    sp.add_argument("page", help="wiki page with a drop table")
    sp.add_argument("-s", "--section", default=None)
    sp.add_argument("--kills", default="1")
    sp.add_argument("--rolls", default=None,
                    help="rolls per kill (default: each entry's own rolls field)")
    sp.add_argument("--method", default="bury")
    sp.add_argument("--save", action="store_true", help="chaos altar 50%% save")
    sp.set_defaults(func=cmd_banked_prayer)

    sp = sub.add_parser("diary", help="achievement diary completion (live GIMClient)")
    sp.add_argument("region", nargs="?", default=None,
                    help="optional region name (fuzzy, e.g. kand, kourend, lum); omit for summary")
    sp.set_defaults(func=cmd_diary)

    return p


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    args.func(args)
