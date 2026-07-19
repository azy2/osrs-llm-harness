"""Joining drops to XP tables — the "banked XP" pattern.

You have a list of drops (from :func:`osrswiki.drops`) and want to know how
much skill XP they're worth when processed (bones buried, herbs cleaned+brewed,
fish cooked, logs fletched/burned). The operation is always the same: **join
drop entries to an XP-per-unit table, multiply, sum.**

The core :func:`banked_xp` join stays I/O-free for testing. The table-fetchers
(``bone_xp_table``, ``prayer_xp``) import :mod:`osrswiki` internally as a
convenience — they fetch (cached) data so the library stays current when Jagex
adds new bones. Documented dependency.
"""

from __future__ import annotations

import warnings

from . import drops as _drops
from . import probability as _p
from .xp import level_for_xp


# ═══════════════════════════════════════════════════════════════════
# Core join (pure, no I/O)
# ═══════════════════════════════════════════════════════════════════


def _casefold_table(xp_table: dict[str, float]) -> dict[str, float]:
    """Case-insensitive index of an XP table for robust name joining."""
    return {k.casefold(): v for k, v in xp_table.items()}


def banked_xp(
    items: list[dict],
    xp_table: dict[str, float],
    default: float = 0.0,
) -> dict:
    """Total XP from processing a collection of items.

    For each drop entry, looks up its name in ``xp_table``, multiplies by
    expected quantity (using osrswiki.drops() structured fields, or a
    caller-provided ``qty`` field), sums.

    Name matching is case-insensitive (so "dragon bones" joins "Dragon
    bones"). Items with no table entry are recorded in ``unmatched``
    regardless of ``default``; when ``default`` is 0 they're skipped, when
    nonzero they contribute the fill value but are still flagged unmatched.

    Returns ``{'total_xp', 'level_reached', 'by_item', 'unmatched'}``.
    """
    table_ci = _casefold_table(xp_table)
    by_item: dict[str, dict[str, float]] = {}
    unmatched: list[str] = []
    total = 0.0

    for entry in items:
        name = entry.get("name", "")
        if not name:
            continue
        key = name.casefold()
        in_table = key in table_ci
        xp_per = table_ci.get(key, default)
        qty = _entry_quantity(entry)
        if qty <= 0:
            continue
        if not in_table:
            if name not in unmatched:
                unmatched.append(name)
            if default == 0.0:
                continue
        xp = qty * xp_per
        total += xp
        by_item.setdefault(name, {"qty": 0.0, "xp": 0.0})
        by_item[name]["qty"] += qty
        by_item[name]["xp"] += xp

    return {
        "total_xp": total,
        "level_reached": _level_for_xp_safe(total),
        "by_item": by_item,
        "unmatched": unmatched,
    }


def banked_xp_from_drops(
    drops_entries: list[dict],
    xp_table: dict[str, float],
    kills: int = 1,
    rolls_per_kill: int | None = None,
) -> dict:
    """Banked XP from N kills worth of drops.

    Uses :func:`osrs_math.drops.expected_over_kills` to get per-item expected
    quantities, then joins to ``xp_table``. ``rolls_per_kill=None`` uses each
    entry's own ``rolls`` field.
    """
    expected = _drops.expected_over_kills(
        drops_entries, kills=kills, rolls_per_kill=rolls_per_kill
    )
    items = [{"name": r["name"], "qty": r["expected_qty"]} for r in expected]
    result = banked_xp(items, xp_table)
    result["kills"] = kills
    return result


def banked_xp_simulated(
    drops_entries: list[dict],
    xp_table: dict[str, float],
    kills: int,
    rolls_per_kill: int | None = None,
    iterations: int = 10000,
    seed: int | None = None,
) -> dict:
    """Same as :func:`banked_xp_from_drops` but via Monte Carlo.

    Shares its loot sampler with :func:`osrs_math.simulate_kills` and uses
    the same case-insensitive name join as :func:`banked_xp`, so all three
    agree on the same inputs.

    Returns a distribution (mean, percentiles) — useful when you want
    '90% chance of at least X XP'. Use the closed-form
    :func:`banked_xp_from_drops` for the mean; use this when you need the
    range (e.g. Moons completion, where kill count varies).
    """
    table = _drops._build_loot_table(drops_entries, rolls_per_kill)
    samples = _drops._simulate_quantity_samples(table, kills, iterations, seed)
    table_ci = _casefold_table(xp_table)

    xp_per_iter = [0.0] * iterations
    unmatched: list[str] = []
    for name, quantities in samples.items():
        xp_per = table_ci.get(name.casefold())
        if xp_per is None:
            if name not in unmatched:
                unmatched.append(name)
            continue
        for i, qty in enumerate(quantities):
            xp_per_iter[i] += qty * xp_per

    res = _p._aggregate(xp_per_iter)
    return {
        "total_xp_mean": res.mean,
        "total_xp_stdev": res.stdev,
        "percentile_5": res.percentile_5,
        "percentile_25": res.percentile_25,
        "percentile_50": res.percentile_50,
        "percentile_75": res.percentile_75,
        "percentile_95": res.percentile_95,
        "level_reached": level_for_xp(int(res.mean)) if res.mean > 0 else None,
        "samples": res.samples,
        "unmatched": unmatched,
        "raw": res.raw,
    }


# ═══════════════════════════════════════════════════════════════════
# Libation bowl (Varlamore: bless bones → chisel to shards → sacrifice)
# ═══════════════════════════════════════════════════════════════════

_LIBATION_XP_PER_SHARD = 5.0          # blessed wine
_LIBATION_SUNFIRE_XP_PER_SHARD = 6.0  # blessed sunfire wine

# Fallback shard yields (from the 'Blessed bone shards' wiki table), used
# only if the wiki fetch fails. Shard counts are stable game data.
_FALLBACK_SHARDS: dict[str, float] = {
    "Bones": 4, "Bat bones": 5, "Big bones": 12, "Zogre bones": 18,
    "Babywyrm bones": 21, "Babydragon bones": 24, "Strykewyrm bones": 37,
    "Wyrm bones": 42, "Sun-kissed bones": 45, "Wyvern bones": 58,
    "Dragon bones": 58, "Drake bones": 67, "Fayrg bones": 67,
    "Lava dragon bones": 68, "Raurg bones": 77, "Frost dragon bones": 84,
    "Hydra bones": 93, "Dagannoth bones": 100, "Ourg bones": 112,
    "Superior dragon bones": 121, "Bone statuette": 125,
}


def libation_xp_table(sunfire: bool = False) -> dict[str, float]:
    """Fetch the 'Blessed bone shards' wiki table → ``{bone_name: xp_per_bone}``
    for the libation bowl (bless → chisel → sacrifice shards; 5 XP/shard with
    blessed wine, 6 with blessed sunfire wine). One cached wiki call.

    Keys are the UNBLESSED bone names (drop tables drop "Dragon bones", not
    "Blessed dragon bones") so the table joins directly against drops. Loose
    shards join too: the table includes ``"Blessed bone shards": 5.0`` (or 6.0).

    Does NOT model Zealot's robes shard-saving (a ~1.05x effective bump).
    """
    per_shard = _LIBATION_SUNFIRE_XP_PER_SHARD if sunfire else _LIBATION_XP_PER_SHARD
    try:
        from osrswiki import Wiki
        wiki = Wiki()
        result: dict[str, float] = {}
        for t in wiki.tables("Blessed bone shards", section="Blessing bones"):
            headers_lower = [h.lower() for h in t.headers]
            name_matches = [i for i, h in enumerate(headers_lower) if "item" in h]
            shard_matches = [i for i, h in enumerate(headers_lower) if "shard" in h]
            if not name_matches or not shard_matches:
                continue
            name_col = name_matches[-1]  # leading icon column duplicates the header
            shard_col = shard_matches[0]
            for row in t.data_rows:
                if len(row) > max(name_col, shard_col):
                    raw = row[name_col].text
                    # Strip the "Blessed " prefix BEFORE cleaning: drop tables
                    # use the unblessed name ("Dragon bones"), and _clean_name
                    # capitalizes the first letter afterwards.
                    if raw.lower().startswith("blessed "):
                        raw = raw[len("Blessed "):]
                    name = _clean_name(raw)
                    shards = _parse_xp(row[shard_col].text)
                    if name and shards > 0 and name.lower() != "item":
                        result[name] = shards * per_shard
        if result:
            result["Blessed bone shards"] = per_shard
            return result
    except Exception:
        pass
    warnings.warn(
        "libation_xp_table: wiki fetch of 'Blessed bone shards' failed; "
        "falling back to a hardcoded shard-yield table that may be stale.",
        UserWarning,
        stacklevel=2,
    )
    fb = {name: shards * per_shard for name, shards in _FALLBACK_SHARDS.items()}
    fb["Blessed bone shards"] = per_shard
    return fb


# ═══════════════════════════════════════════════════════════════════
# XP table helpers (fetch from osrswiki, cached)
# ═══════════════════════════════════════════════════════════════════


# Offering methods: {method: (multiplier, bone_save_chance)}.
# Multipliers are relative to burying (1x). bone_save_chance is the
# probability a bone is NOT consumed (Chaos altar = 50%). Verified against
# the OSRS wiki (Bones intro / Prayer training / Gilded altar pages).
_OFFERING_METHODS: dict[str, tuple[float, float]] = {
    "bury": (1.0, 0.0),
    "gilded_altar": (3.5, 0.0),        # 2 burners lit (350%)
    "gilded_altar_1": (3.0, 0.0),      # 1 burner (300%)
    "gilded_altar_0": (2.5, 0.0),      # 0 burners (250%)
    "ectofuntus": (4.0, 0.0),
    "chaos_temple": (3.5, 0.5),        # chaos altar: 3.5x + 50% bone save
    "sacred_bone_burner": (3.0, 0.0),  # Crypt of the Moon, Forthos Dungeon (300%)
}


def offering_methods() -> list[dict]:
    """List of offering methods with multipliers.

    Returns ``[{'method', 'mult', 'bone_save', 'effective_mult'}]``.

    The Varlamore libation bowl is NOT here — it's a shard-conversion
    system, not a multiplier on bury XP. Use :func:`libation_xp_table`.
    """
    out = []
    for method, (mult, save) in _OFFERING_METHODS.items():
        effective = mult / (1.0 - save) if save < 1.0 else mult
        out.append({
            "method": method,
            "mult": mult,
            "bone_save": save,
            "effective_mult": effective,
        })
    return out


def _bury_xp_table() -> dict[str, float]:
    """Fetch the 'Remains' wiki table → ``{bone_name: bury_xp}``.

    Cached by osrswiki. Falls back to a small hardcoded table if the wiki
    fetch fails — loudly (a ``UserWarning``), because a silent fallback
    would produce confidently wrong XP values for any bone missing from the
    22-entry table.
    """
    try:
        from osrswiki import Wiki
        wiki = Wiki()
        # The 'Remains' page has sections for bones, ashes, shade remains, etc.
        # Pull from every section so we get all remains types.
        result: dict[str, float] = {}
        for section in ("Bones", "Untradeable bones", "Demonic ashes", "Shade remains"):
            try:
                tables = wiki.tables("Remains", section=section)
            except Exception:
                continue
            for t in tables:
                if not t.headers:
                    continue
                headers_lower = [h.lower() for h in t.headers]
                # Name column: columns whose header mentions bones/ashes/etc.
                # These tables lead with an icon column whose header DUPLICATES
                # the name header (['Bones', 'Bones', ...] with empty icon
                # cells), so take the LAST keyword match, not the first.
                name_matches = [
                    i for i, h in enumerate(headers_lower)
                    if any(k in h for k in ("bone", "ash", "remain", "head"))
                ]
                name_col = name_matches[-1] if name_matches else (1 if len(t.headers) > 1 else 0)
                xp_col = None
                for i, h in enumerate(headers_lower):
                    if "base xp" in h or h == "xp" or "experience" in h:
                        xp_col = i
                        break
                if xp_col is None:
                    continue
                for row in t.data_rows:
                    if len(row) > max(name_col, xp_col):
                        name = _clean_name(row[name_col].text)
                        xp = _parse_xp(row[xp_col].text)
                        if name and xp > 0:
                            result[name] = xp
        if result:
            return result
    except Exception:
        pass
    warnings.warn(
        "bone_xp_table: wiki fetch of 'Remains' failed or returned nothing; "
        "falling back to a hardcoded 22-bone table that may be stale or "
        "missing newer bones. Treat unmatched bones as 0 XP with suspicion.",
        UserWarning,
        stacklevel=3,
    )
    return _FALLBACK_BONES


def _parse_xp(s: str) -> float:
    """Parse an XP string like '4.5' or '4.5 XP' → float."""
    import re
    m = re.search(r"\d+(?:\.\d+)?", s.replace(",", ""))
    return float(m.group(0)) if m else 0.0


def _clean_name(s: str) -> str:
    """Strip citation markers ('Superior dragon bones[f]' → 'Superior dragon bones')
    and normalize case: wiki table cells render some item names lowercase (link
    display text), but OSRS item names always start with a capital letter and
    drop entries use that canonical form — so we capitalize the first letter."""
    import re
    name = re.sub(r"\[[^\]]*\]", "", s).strip()
    return name[:1].upper() + name[1:] if name else name


# Fallback bone XP table (bury values), used only if the wiki fetch fails.
# Mirrors the live 'Remains' wiki table (last synced against it when the
# parser was fixed); the loud UserWarning on fallback tells you to distrust it.
_FALLBACK_BONES: dict[str, float] = {
    "Abyssal ashes": 85.0,
    "Asyn remains": 79.5,
    "Babydragon bones": 30.0,
    "Bat bones": 5.3,
    "Big bones": 15.0,
    "Bones": 4.5,
    "Burnt bones": 4.5,
    "Dagannoth bones": 125.0,
    "Dragon bones": 72.0,
    "Drake bones": 80.0,
    "Fayrg bones": 84.0,
    "Fiendish ashes": 10.0,
    "Fiyr remains": 100.0,
    "Frost dragon bones": 100.0,
    "Hydra bones": 110.0,
    "Infernal ashes": 110.0,
    "Jogre bones": 15.0,
    "Lava dragon bones": 85.0,
    "Loar remains": 25.0,
    "Malicious ashes": 65.0,
    "Monkey bones": 5.0,
    "Ourg bones": 140.0,
    "Phrin remains": 37.5,
    "Raurg bones": 96.0,
    "Riyl remains": 61.0,
    "Shaikahan bones": 25.0,
    "Strykewyrm bones": 60.0,
    "Superior dragon bones": 150.0,
    "Urium remains": 120.5,
    "Vile ashes": 25.0,
    "Wolf bones": 4.5,
    "Wyrm bones": 50.0,
    "Wyrmling bones": 21.0,
    "Wyvern bones": 72.0,
    "Zogre bones": 22.5,
}


def bone_xp_table(
    method: str = "bury", chaos_altar_save: bool = False
) -> dict[str, float]:
    """Fetch the 'Remains' wiki table and return ``{bone_name: xp_per_unit}``
    for a given offering method. One cached wiki call.

    ``method`` is one of: ``'bury'``, ``'gilded_altar'``, ``'ectofuntus'``,
    ``'chaos_temple'``, ``'libation'``, ``'libation_sunfire'``, etc. The
    ``libation*`` methods dispatch to :func:`libation_xp_table` (the Varlamore
    shard system — it doesn't fit the multiplier model). If
    ``chaos_altar_save=True``, the 50% bone-save chance is baked into the XP
    values (effective 7x for chaos temple).
    """
    if method.startswith("libation"):
        return libation_xp_table(sunfire="sunfire" in method)
    base = _bury_xp_table()
    mult, save = _OFFERING_METHODS.get(method, (1.0, 0.0))
    if chaos_altar_save:
        save = max(save, 0.5)
    effective = mult / (1.0 - save) if save < 1.0 else mult
    return {name: xp * effective for name, xp in base.items()}


def prayer_xp(
    bone_name: str, method: str = "bury", chaos_altar_save: bool = False
) -> float:
    """Single-bone XP lookup. Fetches the table (cached) and returns the value.

    >>> # Wyrmling bones at chaos temple with save = 21 * 7 = 147
    >>> prayer_xp("Wyrmling bones", "chaos_temple", True)
    147.0
    """
    table = bone_xp_table(method, chaos_altar_save)
    # Exact match, then case-insensitive, then substring.
    if bone_name in table:
        return table[bone_name]
    lower = bone_name.lower()
    for name, xp in table.items():
        if name.lower() == lower:
            return xp
    for name, xp in table.items():
        if lower in name.lower():
            return xp
    return 0.0


# ═══════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════


def _entry_quantity(entry: dict) -> float:
    """Extract quantity from a drop entry or ``{qty: ...}`` dict."""
    if "qty" in entry:
        try:
            return float(entry["qty"])
        except (TypeError, ValueError):
            pass
    if "expected_qty" in entry:
        try:
            return float(entry["expected_qty"])
        except (TypeError, ValueError):
            pass
    return _drops.avg_quantity(entry)


def _level_for_xp_safe(xp: float) -> int | None:
    """Level reached for a total XP amount, or None if xp <= 0."""
    if xp <= 0:
        return None
    return level_for_xp(int(xp))
