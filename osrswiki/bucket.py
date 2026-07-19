"""Client for the OSRS Wiki's Bucket extension — structured data queries.

The wiki stores machine-readable data (every drop line, every item
infobox, every monster infobox) in "buckets" written by the pages' Lua
modules. The ``action=bucket`` API endpoint evaluates a Bucket Lua
expression and returns rows as JSON — one HTTP call, no HTML parsing.

Example::

    bucket('dropsline')
        .where('page_name', 'Abyssal demon')
        .select('page_name_sub', 'item_name', 'drop_json')
        .run()

This module provides:

- :class:`BucketQuery` — a small query builder that emits the Lua DSL.
- :data:`BUCKET_SCHEMAS` — known field names for the common buckets
  (transcribed from the wiki's Lua modules; used for local validation
  and LLM discovery). Unknown buckets still work — the API's own error
  message (``Field X not found in bucket Y``) is surfaced verbatim.

Every bucket row always carries the implicit fields ``page_name``,
``page_name_sub`` and ``subversion`` — ``page_name_sub`` is
``"Page#Version"`` for versioned pages (e.g. ``Abyssal demon#Standard``).
"""

from __future__ import annotations

from typing import Any

from .client import ApiClient, WikiError

# ═══════════════════════════════════════════════════════════════════
# Known bucket schemas (from Module:Infobox Item / Infobox Monster /
# DropsLine on the wiki). Sets of valid selectable field names.
# ═══════════════════════════════════════════════════════════════════

#: Fields every row has regardless of bucket (implicit Bucket columns).
COMMON_FIELDS: frozenset[str] = frozenset({"page_name", "page_name_sub", "subversion"})

BUCKET_SCHEMAS: dict[str, frozenset[str]] = {
    # Written by Module:DropsLine. One row per DropsLine per page version.
    # ``drop_json`` is a JSON string holding the full structured entry:
    # Dropped item, Drop Quantity, Quantity Low/High, Rarity, Rolls,
    # Drop Value (per-unit high alch), Drop type (combat/thieving/...),
    # Drop level, League region, Rarity Notes, Name Notes, Approx, ...
    "dropsline": COMMON_FIELDS
    | frozenset({"item_name", "rare_drop_table", "drop_json"}),
    # Written by Module:Infobox Item.
    "infobox_item": COMMON_FIELDS
    | frozenset({
        "version_anchor", "release_date", "removal_date", "item_id",
        "examine", "high_alchemy_value", "is_members_only", "value",
        "weight", "item_name", "image", "buy_limit", "league_region",
        "default_version", "quest", "tradeable",
    }),
    # Written by Module:Infobox Monster.
    "infobox_monster": COMMON_FIELDS
    | frozenset({
        "is_members_only", "release_date", "id", "image", "combat_level",
        "examine", "poisonous", "attribute", "hitpoints", "max_hit",
        "slayer_level", "slayer_experience", "uses_skill", "assigned_by",
        "attack_level", "strength_level", "defence_level", "ranged_level",
        "magic_level", "magic_attack_bonus", "range_attack_bonus",
        "stab_defence_bonus", "slash_defence_bonus", "crush_defence_bonus",
        "magic_defence_bonus", "light_range_defence_bonus",
        "standard_range_defence_bonus", "heavy_range_defence_bonus",
        "attack_bonus", "strength_bonus", "range_strength_bonus",
        "magic_damage_bonus", "version_anchor", "name", "slayer_category",
        "poison_resistance", "venom_resistance", "thrall_immune",
        "cannon_immune", "burn_immune", "attack_style", "attack_speed",
        "experience_bonus", "flat_armour", "size", "freeze_resistance",
        "elemental_weakness", "elemental_weakness_percent", "league_region",
    }),
}


def schema(bucket_name: str) -> frozenset[str] | None:
    """Known selectable fields for ``bucket_name``, or ``None`` if unknown."""
    return BUCKET_SCHEMAS.get(bucket_name)


# ═══════════════════════════════════════════════════════════════════
# Lua DSL emission
# ═══════════════════════════════════════════════════════════════════


def _lua_string(value: str) -> str:
    """Quote a Python string as a Lua single-quoted string literal."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _lua_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    return _lua_string(str(value))


def _lua_clause(clause: tuple) -> str:
    """``('page_name', 'X')`` → ``{'page_name','X'}``; len-3 keeps the op."""
    if len(clause) == 2:
        field, value = clause
        return "{" + _lua_string(str(field)) + "," + _lua_value(value) + "}"
    if len(clause) == 3:
        field, op, value = clause
        return (
            "{" + _lua_string(str(field)) + ","
            + _lua_string(str(op)) + "," + _lua_value(value) + "}"
        )
    raise ValueError(f"where clause must have 2 or 3 elements, got {clause!r}")


class _Or:
    """Marker for ``bucket.Or(...)`` clauses."""

    def __init__(self, *clauses: tuple) -> None:
        self.clauses = clauses

    def lua(self) -> str:
        return "bucket.Or(" + ",".join(_lua_clause(c) for c in self.clauses) + ")"


def Or(*clauses: tuple) -> _Or:
    """Build an OR group: ``Or(('page_name','X'), ('page_name_sub','X'))``."""
    return _Or(*clauses)


# ═══════════════════════════════════════════════════════════════════
# Query builder
# ═══════════════════════════════════════════════════════════════════


class BucketQuery:
    """Fluent builder for a Bucket Lua query.

    Methods return ``self`` for chaining; :meth:`run` executes via the
    API and returns a list of row dicts (values are typed: numbers,
    booleans, lists for multi-valued fields).
    """

    def __init__(self, client: "BucketClient", bucket_name: str) -> None:
        self._client = client
        self._bucket = bucket_name
        self._selects: list[str] = []
        self._wheres: list[str] = []
        self._limit: int | None = None
        self._sub: str | None = None

    def select(self, *fields: str) -> "BucketQuery":
        """Fields to return. Required — the API rejects empty selects."""
        known = BUCKET_SCHEMAS.get(self._bucket)
        for f in fields:
            if known is not None and f not in known:
                raise ValueError(
                    f"Unknown field {f!r} for bucket {self._bucket!r}. "
                    f"Known fields: {sorted(known)}"
                )
        self._selects.extend(fields)
        return self

    def where(self, *args: Any) -> "BucketQuery":
        """Filter rows.

        Forms::

            .where('page_name', 'Abyssal demon')      # equality
            .where('combat_level', '>', 100)          # comparison
            .where(Or(('item_name', 'X'), ('item_name', 'Y')))
        """
        if len(args) == 1 and isinstance(args[0], _Or):
            self._wheres.append(args[0].lua())
        elif len(args) == 2:
            self._wheres.append(_lua_clause((args[0], args[1])))
        elif len(args) == 3:
            self._wheres.append(_lua_clause((args[0], args[1], args[2])))
        else:
            raise ValueError(f"where() takes (field, value), (field, op, value), or Or(...); got {args!r}")
        return self

    def limit(self, n: int) -> "BucketQuery":
        self._limit = int(n)
        return self

    def sub(self, name: str) -> "BucketQuery":
        """Restrict to a subversion (rarely needed; ``page_name_sub`` is
        usually the field you want to filter on)."""
        self._sub = name
        return self

    def to_lua(self) -> str:
        """Render the query as a Bucket Lua expression (without ``.run()``)."""
        parts = [f"bucket({_lua_string(self._bucket)})"]
        if self._sub is not None:
            parts.append(f".sub({_lua_string(self._sub)})")
        for w in self._wheres:
            parts.append(f".where({w})")
        if self._selects:
            parts.append(".select(" + ",".join(_lua_string(f) for f in self._selects) + ")")
        if self._limit is not None:
            parts.append(f".limit({self._limit})")
        return "".join(parts)

    def run(self, *, cached: bool = True) -> list[dict[str, Any]]:
        """Execute and return rows."""
        return self._client.run(self.to_lua() + ".run()", cached=cached)

    def __repr__(self) -> str:
        return f"BucketQuery({self.to_lua()!r})"


# ═══════════════════════════════════════════════════════════════════
# Client
# ═══════════════════════════════════════════════════════════════════


class BucketClient:
    """Executes Bucket queries through the MediaWiki API."""

    def __init__(self, api: ApiClient) -> None:
        self.api = api

    def query(self, bucket_name: str) -> BucketQuery:
        """Start building a query over ``bucket_name``."""
        return BucketQuery(self, bucket_name)

    def run(self, lua_query: str, *, cached: bool = True) -> list[dict[str, Any]]:
        """Run a raw Bucket Lua expression (must end in ``.run()``).

        Returns the list of row dicts. Raises :class:`WikiError` on API
        errors (unknown bucket, unknown field, missing ``.run()``).
        """
        data = self.api.get(
            {"action": "bucket", "query": lua_query}, cached=cached
        )
        result = data.get("bucket")
        if isinstance(result, dict) and "bucketName" in result:
            # The API echoes the query plan when the expression evaluates
            # to a query object instead of rows — i.e. missing .run().
            raise WikiError(
                f"Bucket query returned a query plan, not rows — did you "
                f"forget .run()? Query: {lua_query!r}"
            )
        if result is None:
            return []
        return result
