"""XP & level math — the universal OSRS XP table.

Every skill uses the same XP curve. This module captures it once.

The XP formula (from the OSRS wiki):

    For level L, XP required = floor(sum_{n=1}^{L-1} floor(n + 300 * 2^(n/7)) / 4)

Key milestones:
    Level 92 = 6,517,253 XP   (~half of 99)
    Level 99 = 13,034,431 XP  (max level for all skills)
    XP cap   = 200,000,000
"""

from __future__ import annotations

import math
from functools import lru_cache

MAX_LEVEL = 99
XP_CAP = 200_000_000
LEVEL_99_XP = 13_034_431
LEVEL_92_XP = 6_517_253

# Pre-computed XP table for levels 1..99 (index 0 = level 1 = 0 XP).
_XP_TABLE: list[int] = []


def _build_xp_table(max_level: int = MAX_LEVEL) -> None:
    global _XP_TABLE
    table = [0]  # level 1 = 0 XP (index 0)
    for level in range(2, max_level + 1):
        points = 0
        for n in range(1, level):
            points += math.floor(n + 300 * (2 ** (n / 7)))
        table.append(math.floor(points / 4))
    _XP_TABLE = table


_build_xp_table(MAX_LEVEL)


@lru_cache(maxsize=256)
def _xp_for_level_raw(level: int) -> int:
    """Compute XP for any level (including virtual > 99) using the formula."""
    if level <= 1:
        return 0
    points = 0
    for n in range(1, level):
        points += math.floor(n + 300 * (2 ** (n / 7)))
    return math.floor(points / 4)


def xp_for_level(level: int) -> int:
    """XP required to reach a level (1-99). 0 for level 1.

    >>> xp_for_level(85)
    3258594
    >>> xp_for_level(92)
    6517253
    >>> xp_for_level(99)
    13034431
    """
    if level <= 1:
        return 0
    if level <= MAX_LEVEL:
        return _XP_TABLE[level - 1]
    return _xp_for_level_raw(level)


def xp_for_virtual_level(level: int) -> int:
    """XP for levels beyond 99 (virtual levels, up to 126/127).

    >>> xp_for_virtual_level(120)
    104273167
    """
    return _xp_for_level_raw(level)


def level_for_xp(xp: int) -> int:
    """Level achieved at a given XP amount (capped at 99).

    >>> level_for_xp(5_000_000)
    89
    >>> level_for_xp(0)
    1
    """
    if xp <= 0:
        return 1
    # Binary search over the 1..99 table.
    lo, hi = 0, len(_XP_TABLE) - 1
    if xp >= _XP_TABLE[hi]:
        return MAX_LEVEL
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _XP_TABLE[mid] <= xp:
            lo = mid
        else:
            hi = mid - 1
    return lo + 1  # table index 0 → level 1


def virtual_level_for_xp(xp: int) -> int:
    """Level beyond 99 if XP exceeds 13,034,431, else the real level.

    >>> virtual_level_for_xp(13_034_431)
    99
    >>> virtual_level_for_xp(104_273_167)
    120
    """
    if xp <= 0:
        return 1
    level = level_for_xp(xp)
    if level < MAX_LEVEL:
        return level
    # Extend past 99.
    level = MAX_LEVEL
    while xp_for_virtual_level(level + 1) <= xp:
        level += 1
        if level >= 1000:  # sanity
            break
    return level


def xp_between(level_a: int, level_b: int) -> int:
    """Total XP between two levels (direction-agnostic).

    >>> xp_between(1, 99)
    13034431
    >>> xp_between(85, 92)
    3258659
    """
    a, b = sorted((level_a, level_b))
    return max(0, xp_for_level(b) - xp_for_level(a))


def xp_remaining(xp: int, target_level: int) -> int:
    """XP still needed from current XP to reach target level."""
    return max(0, xp_for_level(target_level) - xp)


# ═══════════════════════════════════════════════════════════════════
# Training / time math
# ═══════════════════════════════════════════════════════════════════


def actions_to_level(current_xp: int, target_xp: int, xp_per_action: float) -> int:
    """Number of actions needed to reach target XP."""
    if xp_per_action <= 0:
        return 0
    return math.ceil(max(0, target_xp - current_xp) / xp_per_action)


def hours_to_level(current_xp: int, target_xp: int, xp_per_hour: float) -> float:
    """Hours of training at a given XP/hr rate."""
    if xp_per_hour <= 0:
        return float("inf")
    return max(0, target_xp - current_xp) / xp_per_hour


def time_to_level(
    current_xp: int,
    target_level: int,
    xp_per_hour: float,
    xp_per_action: float | None = None,
) -> dict:
    """Full time breakdown.

    Returns ``{'hours', 'minutes', 'seconds'}``. If ``xp_per_action`` is
    given, also includes ``'actions'`` (how many training actions the grind
    takes). Without it no action count is reported — an action count derived
    from XP/hr alone would be meaningless.
    """
    target_xp = xp_for_level(target_level)
    needed = max(0, target_xp - current_xp)
    hours = needed / xp_per_hour if xp_per_hour > 0 else float("inf")
    total_seconds = hours * 3600
    result: dict = {
        "hours": hours,
        "minutes": total_seconds / 60,
        "seconds": total_seconds,
    }
    if xp_per_action is not None and xp_per_action > 0:
        result["actions"] = math.ceil(needed / xp_per_action)
    return result


def xp_table(start: int = 1, end: int = MAX_LEVEL, xp_per_action: float | None = None) -> list[dict]:
    """List of ``{level, xp, xp_for_next, actions_at_rate}`` for a range.

    ``xp_for_next`` is None only for the final row requested (so ranges past
    99 still get per-level deltas for virtual levels).
    """
    rows = []
    for level in range(start, end + 1):
        xp = xp_for_level(level)
        nxt = xp_for_level(level + 1) if level < end else None
        row: dict = {
            "level": level,
            "xp": xp,
            "xp_for_next": (nxt - xp) if nxt is not None else None,
        }
        if xp_per_action is not None and xp_per_action > 0:
            row["actions_at_rate"] = math.ceil((nxt - xp) / xp_per_action) if nxt else None
        rows.append(row)
    return rows


def xp_progress(xp: int, target_level: int) -> dict:
    """Progress report: current_level, target_level, xp_into_level,
    xp_remaining_in_level, percent_complete.

    >>> d = xp_progress(5_000_000, 85)
    >>> d['current_level']
    89
    """
    current_level = level_for_xp(xp)
    current_level_xp = xp_for_level(current_level)
    next_level_xp = xp_for_level(current_level + 1) if current_level < MAX_LEVEL else LEVEL_99_XP
    xp_into_level = xp - current_level_xp
    xp_span = next_level_xp - current_level_xp
    target_xp = xp_for_level(target_level)
    remaining = max(0, target_xp - xp)
    return {
        "current_level": current_level,
        "target_level": target_level,
        "xp_into_level": xp_into_level,
        "xp_remaining_in_level": max(0, next_level_xp - xp) if current_level < MAX_LEVEL else 0,
        "level_span": xp_span,
        "percent_into_level": (xp_into_level / xp_span * 100) if xp_span else 0.0,
        "xp_remaining_to_target": remaining,
        "percent_to_target": (1 - remaining / (target_xp - current_level_xp)) * 100
        if target_xp > current_level_xp and remaining > 0
        else 100.0,
    }


# ═══════════════════════════════════════════════════════════════════
# Training plans
# ═══════════════════════════════════════════════════════════════════


def plan(
    current_level: int,
    target_level: int,
    xp_per_hour: float,
    hours_per_day: float | None = None,
    xp_per_action: float | None = None,
) -> dict:
    """Training plan: ``{'current_level', 'target_level', 'current_xp',
    'target_xp', 'xp_needed', 'hours', 'days', 'summary'}``.

    If ``hours_per_day`` is given, ``days`` is a real estimate (else None).
    If ``xp_per_action`` is given, an ``'actions'`` key is included.
    """
    current_xp = xp_for_level(current_level)
    target_xp = xp_for_level(target_level)
    needed = max(0, target_xp - current_xp)
    hours = needed / xp_per_hour if xp_per_hour > 0 else float("inf")
    result = {
        "current_level": current_level,
        "target_level": target_level,
        "current_xp": current_xp,
        "target_xp": target_xp,
        "xp_needed": needed,
        "hours": hours,
        "days": (hours / hours_per_day) if hours_per_day else None,
        "summary": "",
    }
    if xp_per_action is not None and xp_per_action > 0:
        result["actions"] = math.ceil(needed / xp_per_action)
    summary = (
        f"Level {current_level} → {target_level}: "
        f"{format_xp(needed)} XP in {format_hours(hours)}"
        f" at {format_xp(int(xp_per_hour))} XP/hr"
    )
    if hours_per_day:
        summary += f" (~{hours / hours_per_day:.1f} days at {hours_per_day}h/day)"
    result["summary"] = summary
    return result


def planning_summary(
    current_xp: int,
    target_level: int,
    xp_per_hour: float,
    action_name: str = "actions",
) -> str:
    """Human-readable training summary."""
    target_xp = xp_for_level(target_level)
    needed = max(0, target_xp - current_xp)
    hours = needed / xp_per_hour if xp_per_hour > 0 else float("inf")
    actions = math.ceil(needed / (xp_per_hour / 3600)) if xp_per_hour > 0 else 0
    return (
        f"Level {level_for_xp(current_xp)} → {target_level}: "
        f"{format_xp(needed)} XP, {format_hours(hours)} "
        f"at {format_xp(int(xp_per_hour))} XP/hr ({actions:,} {action_name})"
    )


# ═══════════════════════════════════════════════════════════════════
# Formatting
# ═══════════════════════════════════════════════════════════════════


def format_xp(xp: int) -> str:
    """1_303_443 → '1,303,443'."""
    return f"{int(xp):,}"


def format_hours(hours: float) -> str:
    """'3h 15m' or '12m' or '45s'."""
    if hours == float("inf"):
        return "∞"
    total_seconds = hours * 3600
    if total_seconds < 60:
        return f"{int(total_seconds)}s"
    total_minutes = int(total_seconds / 60)
    h = total_minutes // 60
    m = total_minutes % 60
    if h == 0:
        return f"{m}m"
    return f"{h}h {m}m"
