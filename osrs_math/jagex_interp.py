"""The Jagex 256-fraction linear interpolation.

Jagex uses the same linear-interpolation pattern for *every* chance-based
skill mechanic in the game: farming yields, herblore success, pickpocketing,
agility obstacle success, hunter catches, all of it. The formula is
identical; only the constant pair (``low_cts``, ``high_cts``) and the "lives"
model differ.

From ``Module:Farming yield calculator`` (and identical in every other Jagex
chance module)::

    raw = floor((low * (99 - level) + high * (level - 1)) / 98)
    chance = raw / 256

- ``low`` / ``high`` are 256-fraction numerators. At level 1, chance ≈ low/256.
  At level 99, chance ≈ high/256. Linear interpolation between them.
- Truncation (floor), not rounding — matches Lua's ``math.modf``.
- Result capped to [0, 255/256].

The CTS constants are game data — they differ per crop, per herb, per
obstacle. The caller looks them up from the wiki Lua module and passes them
in. **The formula is the repeated part; the constants are the one-off lookup.**
"""

from __future__ import annotations

import math


def raw_interp(low: int, high: int, level: int) -> int:
    """The raw 256-fraction numerator before dividing.

    ``floor((low*(99-level) + high*(level-1)) / 98)``. For callers who need
    the integer (e.g. to apply custom modifiers).

    >>> raw_interp(39, 80, 99)
    80
    >>> raw_interp(39, 80, 1)
    39
    """
    if level <= 1:
        return low
    if level >= 99:
        return high
    return math.floor((low * (99 - level) + high * (level - 1)) / 98)


def interp_chance(low: int, high: int, level: int) -> float:
    """Bare interpolation, no modifiers. ``raw_interp(low, high, level) / 256``.

    Capped to ``[0, 255/256]``.

    >>> round(interp_chance(39, 80, 99), 4)
    0.3125
    """
    raw = raw_interp(low, high, level)
    return min(255 / 256, max(0.0, raw / 256))


def chance_to_save(
    low_cts: int,
    high_cts: int,
    level: int,
    item_bonus: float = 0.0,
    flat_bonus: int = 0,
    multiplicative_bonus: float = 0.0,
) -> float:
    """The core 256-interpolation with the standard modifier order:

    1. Apply ``item_bonus`` (multiplicative to CTS, floored)
    2. Apply ``flat_bonus`` (additive)
    3. Apply ``multiplicative_bonus`` (multiplicative, floored)
    4. Interpolate low/high across level

    Returns 0.0-1.0.

    >>> # ranarr save chance at 99 farming, Kandarin Hard, magic secateurs
    >>> round(chance_to_save(39, 80, 99, item_bonus=0.1, flat_bonus=17), 4)
    0.4102
    """
    low = low_cts
    high = high_cts
    # 1. item_bonus (e.g. magic secateurs +10%)
    if item_bonus:
        low = math.floor(low * (1.0 + item_bonus))
        high = math.floor(high * (1.0 + item_bonus))
    # 2. flat_bonus (e.g. Kandarin diary +17)
    low += flat_bonus
    high += flat_bonus
    # 3. multiplicative_bonus (e.g. Attas plant +5%)
    if multiplicative_bonus:
        low = math.floor(low * (1.0 + multiplicative_bonus))
        high = math.floor(high * (1.0 + multiplicative_bonus))
    # 4. Interpolate.
    raw = raw_interp(low, high, level)
    return min(255 / 256, max(0.0, raw / 256))


def yield_from_lives(
    low_cts: int,
    high_cts: int,
    level: int,
    lives: int,
    item_bonus: float = 0.0,
    flat_bonus: int = 0,
    multiplicative_bonus: float = 0.0,
) -> float:
    """Expected yield = ``lives / (1 - chance_to_save)``.

    The standard "farming yield" formula. ``lives`` comes from compost tier
    (3 = no compost, 6 = ultracompost).

    >>> # giant seaweed, supercompost (lives=5), 99 farm
    >>> round(yield_from_lives(150, 210, 99, lives=5), 1)
    27.8
    """
    save = chance_to_save(low_cts, high_cts, level, item_bonus, flat_bonus, multiplicative_bonus)
    if save >= 1.0:
        return float("inf")
    return lives / (1.0 - save)


def expected_actions_until_failure(save_chance: float, starting_lives: int) -> float:
    """How many harvest actions before the patch depletes.

    ``starting_lives / (1 - save_chance)``. Same math as
    :func:`yield_from_lives`, but takes an already-computed save chance
    (e.g. from :func:`chance_to_save` or :func:`interp_chance`) and is
    expressed for non-farming contexts (mining/woodcutting deplete mechanics).
    """
    if save_chance >= 1.0:
        return float("inf")
    return starting_lives / (1.0 - save_chance)
