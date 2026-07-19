"""Game-tick time math — the universal OSRS clock.

Everything in OSRS runs on the 0.6-second game tick. Skilling rates, combat
speeds, and AFK timers are all expressed in ticks, so converting between
ticks, actions, and wall-clock time is one of the most repeated calculations
in the game. These helpers capture it once.

    >>> ticks_to_seconds(100)
    60.0
    >>> actions_per_hour(4)      # 4-tick action (e.g. tick-perfect cooking)
    1500.0
"""

from __future__ import annotations

TICK_SECONDS = 0.6
"""Duration of one game tick in seconds."""

TICKS_PER_HOUR = 6000
"""Game ticks in one hour (3600 / 0.6)."""


def ticks_to_seconds(ticks: float) -> float:
    """Convert game ticks to seconds."""
    return ticks * TICK_SECONDS


def seconds_to_ticks(seconds: float) -> float:
    """Convert seconds to game ticks (float — round as needed)."""
    return seconds / TICK_SECONDS


def ticks_to_minutes(ticks: float) -> float:
    """Convert game ticks to minutes."""
    return ticks * TICK_SECONDS / 60.0


def ticks_to_hours(ticks: float) -> float:
    """Convert game ticks to hours."""
    return ticks * TICK_SECONDS / 3600.0


def actions_per_hour(ticks_per_action: float) -> float:
    """Actions per hour for an action that takes ``ticks_per_action`` ticks.

    >>> actions_per_hour(3)     # 3-tick action
    2000.0
    """
    if ticks_per_action <= 0:
        return 0.0
    return TICKS_PER_HOUR / ticks_per_action


def per_hour(amount_per_action: float, ticks_per_action: float) -> float:
    """Hourly rate for anything measured per action: XP, GP, items, casts.

    ``per_hour(87.5, 3)`` = 175k XP/hr for 87.5-XP 3-tick actions.

    >>> per_hour(100, 4)
    150000.0
    """
    return amount_per_action * actions_per_hour(ticks_per_action)


def time_for_actions(actions: float, ticks_per_action: float) -> float:
    """Seconds to perform ``actions`` actions at ``ticks_per_action`` ticks each."""
    return actions * ticks_per_action * TICK_SECONDS
