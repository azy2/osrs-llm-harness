"""High-level extractors that turn raw wiki responses into clean structured data.

These sit on top of the :mod:`osrswiki.client` API client, the
:mod:`osrswiki.bucket` structured-data client, and the
:mod:`osrswiki.wikitext` / :mod:`osrswiki.tables` parsers.

Conventions for drop entries (:class:`DropEntry`):

- ``rarity`` is the wiki's display string (``"2 × 1/1,024"``, ``"Always"``).
- ``rarity_fraction`` / ``per_roll_fraction`` are canonical machine
  fractions: comma-free (``"1/1024"``), and ``"1/1"`` for ``Always``.
- Every entry carries provenance when known: ``section``/``table_caption``
  (HTML path) and ``version``/``drop_type``/``league_region`` (bucket path).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .tables import (
    Cell,
    Table,
    parse_tables,
    resolve_citations,
    resolve_ref_ids,
)
from .wikitext import clean_value, find_template, parse_template, split_template_params


# ═══════════════════════════════════════════════════════════════════
# Infobox
# ═══════════════════════════════════════════════════════════════════


def parse_infobox(wikitext: str, template: str = "Infobox Item") -> dict[str, str] | None:
    """Parse an infobox template from wikitext into a clean ``{key: value}`` dict.

    Handles versioned infoboxes (``version1``, ``version2``, …) by returning
    only the *base* (unversioned) keys, plus a ``versions`` list of dicts
    when version-specific keys exist.
    """
    raw = parse_template(wikitext, template)
    if raw is None:
        return None
    result: dict[str, str] = {}
    versions: list[dict[str, str]] = []
    # Discover version count.
    version_names: dict[int, str] = {}
    for key in list(raw):
        m = re.fullmatch(r"version(\d+)", key)
        if m:
            idx = int(m.group(1))
            version_names[idx] = clean_value(raw[key])
    n_versions = max(version_names, default=0)
    # Split keys into base vs versioned.
    versioned_keys: set[str] = set()
    for key in raw:
        m = re.match(r"^(.+?)(\d+)$", key)
        if m and n_versions and int(m.group(2)) in version_names:
            versioned_keys.add(key)
    for key, value in raw.items():
        if key in versioned_keys:
            continue
        if re.fullmatch(r"version\d+", key):
            continue
        result[key] = clean_value(value)
    if n_versions:
        for i in range(1, n_versions + 1):
            v: dict[str, str] = {"name": version_names.get(i, "")}
            for key, value in raw.items():
                m = re.match(r"^(.+?)(\d+)$", key)
                if m and int(m.group(2)) == i:
                    v[m.group(1)] = clean_value(value)
            versions.append(v)
        result["versions"] = versions  # type: ignore[assignment]
    return result


# ═══════════════════════════════════════════════════════════════════
# Quest
# ═══════════════════════════════════════════════════════════════════


@dataclass
class Requirement:
    type: str  # "skill" | "quest" | "quest_points" | "item" | "text"
    skill: str | None = None
    level: str | None = None
    points: str | None = None
    boostable: bool = True
    required_to_start: bool = False
    name: str | None = None
    notes: str | None = None
    text: str | None = None


@dataclass
class Reward:
    type: str  # "xp" | "item" | "text" | "quest_points" | "xp_and_item"
    skill: str | None = None
    xp: str | None = None
    name: str | None = None
    notes: str | None = None
    text: str | None = None


def _strip_bullets(line: str) -> str:
    return re.sub(r"^\*+\s*", "", line).strip()


def _parse_scp(line: str) -> dict[str, Any] | None:
    """Parse a ``{{SCP|Skill|level|...}}`` template invocation from a line."""
    span = find_template(line, "SCP")
    if span is None:
        return None
    inner = line[span[0] + 2 : span[1] - 2]
    parts = split_template_params(inner)
    fields = [v for _, v in parts]
    if not fields:
        return None
    skill = clean_value(fields[0]) if len(fields) >= 1 else ""
    level = clean_value(fields[1]) if len(fields) >= 2 else ""
    return {"skill": skill, "level": level}


def _parse_quest_requirements(raw: str, *, default_link_type: str = "item") -> list[Requirement]:
    """Parse the ``requirements`` / ``items`` field of a Quest details template.

    ``default_link_type`` controls how a bare ``[[X]]`` link is classified:
    the ``requirements`` param lists quests (pass ``"quest"``), the
    ``items`` param lists items (pass ``"item"``).
    """
    requirements: list[Requirement] = []
    lines = raw.split("\n")
    in_quest_block = False
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("|"):
            continue
        content = _strip_bullets(stripped)
        if not content:
            continue

        # A header like "Completion of the following quests:" toggles the
        # quest block. It is often bulleted, so check the de-bulleted text
        # (headers are plain text — no links, no SCP templates).
        if "[[" not in content and "{{" not in content:
            if "completion of the following" in content.lower():
                in_quest_block = True
                continue
            # Bolded sub-headers (e.g. '''To start the quest...''') are
            # context text, not requirements — but keep them as text reqs
            # only if they carry information beyond a colon-header.
            if content.startswith("'''") or content.endswith(":"):
                in_quest_block = False
                continue

        # {{SCP|Skill|level}} — skill or quest point requirement
        scp = _parse_scp(content)
        if scp:
            skill = scp["skill"]
            level = scp["level"]
            boostable = not bool(re.search(r"\{\{Boostable\s*\|\s*no", content, re.I)) and "not boostable" not in content.lower()
            req_start = bool(re.search(r"\{\{Questreqstart\s*\|\s*yes", content, re.I)) or "required to start" in content.lower()
            if skill.lower() == "quest" or skill.lower() == "quest points":
                requirements.append(Requirement(
                    type="quest_points", points=level, required_to_start=req_start,
                ))
            else:
                requirements.append(Requirement(
                    type="skill", skill=skill, level=level,
                    boostable=boostable, required_to_start=req_start,
                ))
            continue

        # [[X]] link — quest or item depending on context.
        link_match = re.search(r"\[\[([^\]]+)\]\]", content)
        if link_match:
            name = link_match.group(1).split("|")[-1].strip()
            after = content[link_match.end():].strip()
            after = re.sub(r"^[\s,.;:()-]*", "", after).strip()
            if in_quest_block:
                rtype = "quest"
            else:
                rtype = default_link_type
            requirements.append(Requirement(
                type=rtype, name=name,
                notes=clean_value(after) if after else None,
            ))
            continue

        # Plain text
        cleaned = clean_value(content)
        if cleaned:
            requirements.append(Requirement(type="text", text=cleaned))
    return requirements


def _parse_quest_rewards(raw: str) -> list[Reward]:
    rewards: list[Reward] = []
    for line in raw.split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("|"):
            continue
        content = _strip_bullets(stripped)
        if not content:
            continue

        scp = _parse_scp(content)
        if scp:
            skill = scp["skill"]
            xp = scp["level"]
            link_match = re.search(r"\[\[([^\]]+)\]\]", content)
            if link_match:
                item = link_match.group(1).split("|")[-1].strip()
                after = content[link_match.end():].strip()
                rewards.append(Reward(
                    type="xp_and_item", skill=skill, xp=xp, name=item,
                    notes=clean_value(after) if after else None,
                ))
            else:
                rewards.append(Reward(type="xp", skill=skill, xp=xp))
            continue

        link_match = re.search(r"\[\[([^\]]+)\]\]", content)
        if link_match:
            name = link_match.group(1).split("|")[-1].strip()
            after = content[link_match.end():].strip()
            after = re.sub(r"^[\s,.;:()-]*", "", after).strip()
            rewards.append(Reward(
                type="item", name=name,
                notes=clean_value(after) if after else None,
            ))
            continue

        cleaned = clean_value(content)
        if cleaned:
            rewards.append(Reward(type="text", text=cleaned))
    return rewards


def parse_quest(wikitext: str) -> dict[str, Any] | None:
    """Parse ``{{Quest details}}`` and ``{{Quest rewards}}`` into structured data.

    Returns ``None`` if the page has no Quest details template.
    """
    details = parse_template(wikitext, "Quest details")
    if not details:
        return None
    rewards_raw = parse_template(wikitext, "Quest rewards") or {}

    result: dict[str, Any] = {
        "difficulty": clean_value(details.get("difficulty", "")),
        "length": clean_value(details.get("length", "")),
        "description": clean_value(details.get("description", "")),
        "start_point": clean_value(details.get("start", "")),
        "series": clean_value(details.get("series", "")),
        "requirements": [
            _req_to_dict(r) for r in _parse_quest_requirements(
                details.get("requirements", ""), default_link_type="quest"
            )
        ],
        "items_required": [
            _req_to_dict(r) for r in _parse_quest_requirements(
                details.get("items", ""), default_link_type="item"
            )
        ],
        "recommended": [
            clean_value(line.strip().lstrip("* "))
            for line in details.get("recommended", "").split("\n")
            if line.strip() and not line.strip().startswith("|")
        ],
        "ironman_concerns": [
            clean_value(line.strip().lstrip("* "))
            for line in details.get("ironman", "").split("\n")
            if line.strip() and not line.strip().startswith("|")
        ],
        "quest_points": clean_value(rewards_raw.get("qp", "")),
        "rewards": [
            _reward_to_dict(r) for r in _parse_quest_rewards(rewards_raw.get("rewards", ""))
        ],
    }
    result["recommended"] = [r for r in result["recommended"] if r]
    result["ironman_concerns"] = [r for r in result["ironman_concerns"] if r]
    if not result["series"]:
        result.pop("series")
    return result


def _req_to_dict(r: Requirement) -> dict[str, Any]:
    d = {"type": r.type}
    if r.skill:
        d["skill"] = r.skill
    if r.points:
        d["points"] = r.points
    if r.level is not None:
        d["level"] = r.level
    d["boostable"] = r.boostable
    d["required_to_start"] = r.required_to_start
    if r.name:
        d["name"] = r.name
    if r.notes:
        d["notes"] = r.notes
    if r.text:
        d["text"] = r.text
    return {k: v for k, v in d.items() if v is not None or k in ("boostable", "required_to_start", "type")}


def _reward_to_dict(r: Reward) -> dict[str, Any]:
    d: dict[str, Any] = {"type": r.type}
    if r.skill:
        d["skill"] = r.skill
    if r.xp:
        d["xp"] = r.xp
    if r.name:
        d["name"] = r.name
    if r.notes:
        d["notes"] = r.notes
    if r.text:
        d["text"] = r.text
    return d


# ═══════════════════════════════════════════════════════════════════
# Drops (monster drop tables)
# ═══════════════════════════════════════════════════════════════════


@dataclass
class DropEntry:
    """One drop-table row, with provenance.

    Provenance fields (``section``, ``table_caption``, ``version``,
    ``drop_type``, ``level``, ``league_region``, ``rare_drop_table``)
    are populated when the data source provides them — bucket-sourced
    entries have version/drop_type/league_region, HTML-sourced entries
    have section/table_caption.
    """

    name: str = ""
    quantity: str = ""
    rarity: str = ""
    rarity_fraction: str | None = None
    rarity_percent: str | None = None
    price: str | None = None
    high_alch: str | None = None
    notes: str | None = None
    citations: list[str] | None = None
    # Structured rarity (parsed from rarity_fraction/rarity).
    rolls: int | None = None
    per_roll_fraction: str | None = None
    per_roll_percent: float | None = None
    # Structured quantity (parsed from quantity).
    quantity_min: int | None = None
    quantity_max: int | None = None
    quantity_noted: bool = False
    # Provenance.
    section: str | None = None
    table_caption: str | None = None
    version: str | None = None
    drop_type: str | None = None
    level: str | None = None
    league_region: str | None = None
    rare_drop_table: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "name": self.name,
            "quantity": self.quantity,
            "rarity": self.rarity,
        }
        if self.rarity_fraction:
            d["rarity_fraction"] = self.rarity_fraction
        if self.rarity_percent:
            d["rarity_percent"] = self.rarity_percent
        if self.rolls is not None:
            d["rolls"] = self.rolls
            d["per_roll_fraction"] = self.per_roll_fraction
            d["per_roll_percent"] = self.per_roll_percent
        if self.quantity_min is not None:
            d["quantity_min"] = self.quantity_min
            d["quantity_max"] = self.quantity_max
            d["quantity_noted"] = self.quantity_noted
        if self.price:
            d["price"] = self.price
        if self.high_alch:
            d["high_alch"] = self.high_alch
        if self.notes:
            d["notes"] = self.notes
        if self.citations:
            d["citations"] = self.citations
        if self.section:
            d["section"] = self.section
        if self.table_caption:
            d["table_caption"] = self.table_caption
        if self.version:
            d["version"] = self.version
        if self.drop_type:
            d["drop_type"] = self.drop_type
        if self.level:
            d["level"] = self.level
        if self.league_region:
            d["league_region"] = self.league_region
        if self.rare_drop_table is not None:
            d["rare_drop_table"] = self.rare_drop_table
        return d


def extract_drops_from_table(
    table: Table, references: dict[str, str] | None = None
) -> list[DropEntry]:
    """Parse a rendered monster drop table (``item-drops`` class) into entries.

    Uses ``data-drop-fraction`` and ``data-sort-value`` attributes from the
    rendered HTML for accurate rarities, plus the item column link text.
    Each entry is stamped with the table's ``section``/``caption`` as
    provenance.

    If ``references`` is provided (from :func:`osrswiki.tables.parse_references`),
    citation markers in the rarity cell are resolved into a ``citations``
    list on each entry (via the structured ``cite_note`` href targets, so
    named markers like ``[d 1]`` resolve as well as numeric ``[1]``).
    """
    entries: list[DropEntry] = []
    # Identify columns from the header row.
    header = table.headers
    col_map = _map_drop_columns(header)
    for row in table.data_rows:
        if not row:
            continue
        entry = _row_to_drop_entry(row, col_map, len(header))
        if not entry.name:
            continue
        entry.section = table.section
        entry.table_caption = table.caption
        if references:
            rarity_cell = _cell_at(row, col_map, "rarity")
            cites: list[str] = []
            if rarity_cell is not None and rarity_cell.ref_ids:
                cites = resolve_ref_ids(rarity_cell.ref_ids, references)
            if not cites and entry.rarity:
                cites = resolve_citations(entry.rarity, references)
            if cites:
                entry.citations = cites
        entries.append(entry)
    return entries


def _cell_at(row: list[Cell], col_map: dict[str, int], role: str) -> Cell | None:
    idx = col_map.get(role)
    if idx is None or idx >= len(row):
        return None
    return row[idx]


def _map_drop_columns(header: list[str]) -> dict[str, int]:
    """Build a {role: column_index} map from header labels."""
    mapping: dict[str, int] = {}
    for i, h in enumerate(header):
        hl = h.lower()
        if "item" in hl:
            mapping["item"] = i
        elif "quantity" in hl or hl == "qty":
            mapping["quantity"] = i
        elif "rarity" in hl:
            mapping["rarity"] = i
        elif "alch" in hl:
            mapping["alch"] = i
        elif "price" in hl or "value" in hl:
            mapping["price"] = i
        elif not mapping.get("item") and not mapping.get("quantity") and not mapping.get("rarity"):
            # First unrecognized column is often the image column.
            mapping.setdefault("image", i)
    return mapping


def _row_to_drop_entry(row: list[Cell], col_map: dict[str, int], ncols: int) -> DropEntry:
    entry = DropEntry()

    item_cell = _cell_at(row, col_map, "item")
    if item_cell:
        entry.name = item_cell.text
    elif col_map.get("image") is not None and len(row) > col_map["image"] + 1:
        # Fallback: item name might be in the column after the image.
        entry.name = row[col_map["image"] + 1].text

    qty_cell = _cell_at(row, col_map, "quantity")
    if qty_cell:
        entry.quantity = qty_cell.text

    rarity_cell = _cell_at(row, col_map, "rarity")
    if rarity_cell:
        entry.rarity = rarity_cell.text
        entry.rarity_fraction = rarity_cell.drop_fraction
        entry.rarity_percent = rarity_cell.drop_percent

    price_cell = _cell_at(row, col_map, "price")
    if price_cell:
        entry.price = price_cell.text
    alch_cell = _cell_at(row, col_map, "alch")
    if alch_cell:
        entry.high_alch = alch_cell.text
    _enrich_drop_entry(entry)
    return entry


# ── Drop field parsing ────────────────────────────────────────────

# Multi-roll notation: "6 × 5/30", "2 × 1/1,024". Comma-safe.
_MULTI_ROLL_RE = re.compile(r"^(\d+)\s*[×x]\s*(\d[\d,]*)\s*/\s*(\d[\d,]*)")
# Plain fraction: "4/128", "1/1,024". Comma-safe.
_PLAIN_FRACTION_RE = re.compile(r"^(\d[\d,]*)\s*/\s*(\d[\d,]*)")
# Matches a quantity range like "42–54", "5-10", "72–120 (noted)",
# or a single number like "1". Captures: min, optional max, trailing notes.
_QTY_RE = re.compile(
    r"^\s*(\d{1,3}(?:,\d{3})*|\d+)\s*(?:[–\-]\s*(\d{1,3}(?:,\d{3})*|\d+))?\s*(.*)$"
)


def _fmt_fraction(num: int, den: int) -> str:
    """Canonical machine fraction: comma-free ``"num/den"``."""
    return f"{num}/{den}"


def parse_rarity(fraction: str | None) -> tuple[int | None, str | None, float | None]:
    """Parse a ``data-drop-fraction`` string into structured fields.

    The wiki encodes multi-roll drops as ``"N × M/D"`` (e.g. ``"6 × 5/30"``
    for 6 rolls each at 5/30). Plain single-roll fractions are ``"M/D"``.
    Thousands separators are handled (``"2 × 1/1,024"`` → rolls 2,
    per-roll ``"1/1024"``).

    Returns ``(rolls, per_roll_fraction, per_roll_percent)``.
    - ``rolls`` is the number of rolls (e.g. 6), or ``None`` if unparseable.
    - ``per_roll_fraction`` is the canonical comma-free per-roll rate
      (e.g. ``"5/30"``), or ``None``.
    - ``per_roll_percent`` is the per-roll rate as a percentage float
      (e.g. 16.6667), or ``None``.
    """
    if not fraction:
        return None, None, None
    s = fraction.strip()
    m = _MULTI_ROLL_RE.match(s)
    if m:
        rolls = int(m.group(1))
        num = int(m.group(2).replace(",", ""))
        den = int(m.group(3).replace(",", ""))
        per_roll = _fmt_fraction(num, den)
        pct = round(num / den * 100, 4) if den else None
        return rolls, per_roll, pct
    m = _PLAIN_FRACTION_RE.match(s)
    if m:
        num = int(m.group(1).replace(",", ""))
        den = int(m.group(2).replace(",", ""))
        pct = round(num / den * 100, 4) if den else None
        return 1, _fmt_fraction(num, den), pct
    return None, None, None


def parse_quantity(quantity: str | None) -> tuple[int | None, int | None, bool]:
    """Parse a drop quantity string into structured fields.

    Handles:
    - Single numbers: ``"1"`` → ``(1, 1, False)``
    - Ranges: ``"42–54"`` or ``"5-10"`` → ``(42, 54, False)``
    - Noted items: ``"42–54 (noted)"`` → ``(42, 54, True)``
    - Comma-separated thousands: ``"1,000"`` → ``(1000, 1000, False)``
    - Unparseable: returns ``(None, None, False)`` (degraded data, no failure).

    Returns ``(min, max, is_noted)``. ``min == max`` for fixed quantities.
    """
    if not quantity:
        return None, None, False
    s = quantity.strip().lower()
    is_noted = "noted" in s
    m = _QTY_RE.match(s)
    if not m:
        return None, None, is_noted
    try:
        lo = int(m.group(1).replace(",", ""))
    except ValueError:
        return None, None, is_noted
    hi_raw = m.group(2)
    if hi_raw:
        try:
            hi = int(hi_raw.replace(",", ""))
        except ValueError:
            hi = lo
    else:
        hi = lo
    return lo, hi, is_noted


def _enrich_drop_entry(entry: DropEntry) -> None:
    """Populate structured rarity/quantity fields on a DropEntry in place.

    ``Always`` rarities normalize to ``1/1`` so downstream math treats
    guaranteed drops as probability 1 instead of missing data.
    """
    fraction = entry.rarity_fraction
    if not fraction and (entry.rarity or "").strip().lower() == "always":
        fraction = "1/1"
        entry.rarity_fraction = "1/1"
    rolls, per_roll_frac, per_roll_pct = parse_rarity(fraction)
    if rolls is not None:
        entry.rolls = rolls
        entry.per_roll_fraction = per_roll_frac
        entry.per_roll_percent = per_roll_pct
    lo, hi, noted = parse_quantity(entry.quantity)
    if lo is not None:
        entry.quantity_min = lo
        entry.quantity_max = hi
        entry.quantity_noted = noted


def parse_drops_wikitext(wikitext: str, section: str | None = None) -> list[dict[str, Any]]:
    """Parse ``{{DropsLine}}`` templates from wikitext (fallback for raw values).

    Returns full :class:`DropEntry` dicts (same schema as the HTML path,
    minus price/alch/provenance which wikitext doesn't carry).
    """
    text = wikitext
    if section:
        m = re.search(
            r"=+\s*" + re.escape(section) + r"\s*=+\s*\n(.*?)(?=\n=+|\Z)",
            wikitext,
            re.DOTALL,
        )
        if m:
            text = m.group(1)
        else:
            return []
    results: list[dict[str, Any]] = []
    from .wikitext import iter_templates

    for name, body, _, _ in iter_templates(text):
        if not name.strip().lower().startswith("dropsline"):
            continue
        params = split_template_params(body)
        entry = DropEntry()
        saw_raritynotes = False
        for key, value in params:
            if key is None:
                continue
            kl = key.strip().lower()
            if kl == "name":
                entry.name = clean_value(value)
            elif kl == "quantity":
                entry.quantity = clean_value(value)
            elif kl == "rarity":
                entry.rarity = clean_value(value)
            elif kl == "raritynotes":
                saw_raritynotes = True
                entry.notes = clean_value(value)
        if not entry.name:
            continue
        # Wikitext rarities are raw ("1/512", "Rare", "1/512{{...}}") —
        # extract the fraction for the machine fields when present.
        if not entry.rarity_fraction:
            fm = re.search(r"\d[\d,]*\s*/\s*\d[\d,]*", entry.rarity)
            if fm:
                entry.rarity_fraction = fm.group(0)
        _enrich_drop_entry(entry)
        d = entry.to_dict()
        if saw_raritynotes:
            d["raritynotes"] = entry.notes or ""  # back-compat key
        results.append(d)
    return results


# ═══════════════════════════════════════════════════════════════════
# Drops from the Bucket dropsline table
# ═══════════════════════════════════════════════════════════════════

_TAG_RE = re.compile(r"<[^>]+>")


def _clean_note(text: str | None) -> str:
    """Strip HTML tags/markup from a bucket note field."""
    if not text:
        return ""
    return _TAG_RE.sub("", text).strip()


def _version_from_page_name_sub(page_name: str, page_name_sub: str | None) -> str | None:
    """``Abyssal demon#Standard`` → ``Standard``; no suffix → ``None``."""
    if not page_name_sub:
        return None
    pns = page_name_sub
    if pns.startswith(page_name + "#"):
        ver = pns[len(page_name) + 1 :]
        return ver or None
    if "#" in pns:
        return pns.split("#", 1)[1] or None
    return None


def _num(value: Any) -> int | None:
    """Coerce a bucket numeric field to int (may arrive as str/float/None)."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None


def drop_entry_from_bucket_row(row: dict[str, Any]) -> DropEntry | None:
    """Build a :class:`DropEntry` from a ``dropsline`` bucket row.

    The row must include ``page_name``, ``page_name_sub``, ``drop_json``
    (and ``rare_drop_table`` for the flag). ``drop_json`` is a JSON string
    holding the structured entry written by ``Module:DropsLine``:
    ``Dropped item``, ``Drop Quantity``, ``Quantity Low/High``,
    ``Rarity``, ``Rolls``, ``Drop Value`` (per-unit high alch),
    ``Drop type``, ``Drop level``, ``League region``, notes.

    ``Drop Value`` is the per-unit high-alchemy value — what an ironman
    actually realizes. GE price is not available from this bucket.
    """
    raw = row.get("drop_json")
    if not raw:
        return None
    try:
        dj = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (json.JSONDecodeError, TypeError):
        return None

    entry = DropEntry()
    entry.name = (dj.get("Dropped item") or "").strip()
    if not entry.name:
        return None
    entry.quantity = str(dj.get("Drop Quantity") or "").strip()

    rarity_str = str(dj.get("Rarity") or "").strip()
    rolls = _num(dj.get("Rolls")) or 1
    if rarity_str.lower() == "always":
        entry.rarity = "Always"
        entry.rarity_fraction = "1/1"
    else:
        fm = re.match(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)", rarity_str)
        if fm:
            num = int(fm.group(1).replace(",", ""))
            den = int(fm.group(2).replace(",", ""))
            entry.rarity_fraction = _fmt_fraction(num, den)
        entry.rarity = f"{rolls} × {rarity_str}" if rolls > 1 and entry.rarity_fraction else rarity_str

    entry.rolls = rolls
    if entry.rarity_fraction:
        _, per_roll_frac, per_roll_pct = parse_rarity(entry.rarity_fraction)
        entry.per_roll_fraction = per_roll_frac
        entry.per_roll_percent = per_roll_pct

    lo = _num(dj.get("Quantity Low"))
    hi = _num(dj.get("Quantity High"))
    if lo is not None:
        entry.quantity_min = lo
        entry.quantity_max = hi if hi is not None else lo
        entry.quantity_noted = "noted" in entry.quantity.lower()
    else:
        qlo, qhi, noted = parse_quantity(entry.quantity)
        if qlo is not None:
            entry.quantity_min, entry.quantity_max, entry.quantity_noted = qlo, qhi, noted

    alch = _num(dj.get("Drop Value"))
    if alch is not None:
        entry.high_alch = f"{alch:,}"

    page_name = str(row.get("page_name") or "")
    entry.version = _version_from_page_name_sub(page_name, row.get("page_name_sub"))
    entry.drop_type = dj.get("Drop type") or None
    level = str(dj.get("Drop level") or "").strip()
    entry.level = level or None
    entry.league_region = dj.get("League region") or None

    notes_parts = []
    for key in ("Name Notes", "Rarity Notes"):
        note = _clean_note(dj.get(key))
        if note:
            notes_parts.append(note)
    alt = str(dj.get("Alt Rarity") or "").strip()
    if alt:
        notes_parts.append(f"alt rarity: {alt}")
    if dj.get("Approx"):
        notes_parts.append("approximate rate")
    entry.notes = "; ".join(notes_parts) or None

    rdt = row.get("rare_drop_table")
    entry.rare_drop_table = bool(rdt) if rdt is not None else None
    return entry


def drop_source_from_bucket_row(row: dict[str, Any]) -> "DropSource | None":
    """Build a :class:`DropSource` from a ``dropsline`` bucket row
    (item-centric direction: every page that drops item X)."""
    raw = row.get("drop_json")
    if not raw:
        return None
    try:
        dj = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (json.JSONDecodeError, TypeError):
        return None
    src = DropSource()
    page_name = str(row.get("page_name") or "")
    src.source = page_name
    src.version = _version_from_page_name_sub(page_name, row.get("page_name_sub"))
    level = str(dj.get("Drop level") or "").strip()
    src.level = level or "N/A"
    src.quantity = str(dj.get("Drop Quantity") or "").strip()
    rarity_str = str(dj.get("Rarity") or "").strip()
    rolls = _num(dj.get("Rolls")) or 1
    if rarity_str.lower() == "always":
        src.rarity = "Always"
        src.rarity_fraction = "1/1"
    else:
        fm = re.match(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)", rarity_str)
        if fm:
            num = int(fm.group(1).replace(",", ""))
            den = int(fm.group(2).replace(",", ""))
            src.rarity_fraction = _fmt_fraction(num, den)
        src.rarity = f"{rolls} × {rarity_str}" if rolls > 1 and src.rarity_fraction else rarity_str
    src.league_region = dj.get("League region") or None
    src.drop_type = dj.get("Drop type") or None
    # Absent/empty field = not flagged as RDT.
    src.via_rare_drop_table = bool(row.get("rare_drop_table"))
    return src


# ═══════════════════════════════════════════════════════════════════
# Drop sources (item → where it drops from)
# ═══════════════════════════════════════════════════════════════════


@dataclass
class DropSource:
    source: str = ""
    level: str = ""
    quantity: str = ""
    rarity: str = ""
    rarity_fraction: str | None = None
    league_region: str | None = None
    version: str | None = None
    drop_type: str | None = None
    #: True when this source reaches the item via the Rare/Gem Drop Table
    #: (bucket path only — the HTML ``{{Drop sources}}`` table omits these).
    via_rare_drop_table: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "source": self.source,
            "level": self.level,
            "quantity": self.quantity,
            "rarity": self.rarity,
        }
        if self.rarity_fraction:
            d["rarity_fraction"] = self.rarity_fraction
        if self.league_region:
            d["league_region"] = self.league_region
        if self.version:
            d["version"] = self.version
        if self.drop_type:
            d["drop_type"] = self.drop_type
        if self.via_rare_drop_table is not None:
            d["via_rare_drop_table"] = self.via_rare_drop_table
        return d


def extract_drop_sources(html: str) -> list[DropSource]:
    """Parse the ``{{Drop sources}}`` table from an item page's rendered HTML."""
    tables = parse_tables(html)
    sources: list[DropSource] = []
    for table in tables:
        if not table.is_drop_table:
            continue
        header = table.headers
        if not any("source" in h.lower() for h in header):
            continue
        col_map = _map_drop_source_columns(header)
        for row in table.data_rows:
            if not row:
                continue
            src = _row_to_drop_source(row, col_map, len(header))
            if src.source:
                sources.append(src)
    return sources


def _map_drop_source_columns(header: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for i, h in enumerate(header):
        hl = h.lower()
        if "source" in hl:
            mapping["source"] = i
        elif "level" in hl:
            mapping["level"] = i
        elif "quantity" in hl or hl == "qty":
            mapping["quantity"] = i
        elif "rarity" in hl:
            mapping["rarity"] = i
        elif "league" in hl or "region" in hl:
            mapping["league"] = i
    return mapping


def _row_to_drop_source(row: list[Cell], col_map: dict[str, int], ncols: int) -> DropSource:
    def get(role: str) -> Cell | None:
        idx = col_map.get(role)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    src = DropSource()
    c = get("source")
    if c:
        src.source = c.text
    c = get("level")
    if c:
        src.level = c.text
    c = get("quantity")
    if c:
        src.quantity = c.text
    c = get("rarity")
    if c:
        src.rarity = c.text
        src.rarity_fraction = c.drop_fraction
    c = get("league")
    if c:
        src.league_region = c.text
    return src


# ═══════════════════════════════════════════════════════════════════
# Monster stats
# ═══════════════════════════════════════════════════════════════════


def parse_monster(wikitext: str) -> dict[str, Any] | None:
    """Parse an ``{{Infobox Monster}}`` template into a clean stat dict.

    Returns ``None`` if the page has no Infobox Monster. Versioned monster
    pages (e.g. different combat stats per location) return a ``versions``
    list in addition to base stats.
    """
    return parse_infobox(wikitext, "Infobox Monster")


# ═══════════════════════════════════════════════════════════════════
# Item bonuses
# ═══════════════════════════════════════════════════════════════════


def parse_item(wikitext: str) -> dict[str, str] | None:
    """Parse an ``{{Infobox Item}}`` template."""
    return parse_infobox(wikitext, "Infobox Item")


def parse_bonuses(wikitext: str) -> dict[str, str] | None:
    """Parse an ``{{Infobox Bonuses}}`` template (combat stats for equipment)."""
    return parse_infobox(wikitext, "Infobox Bonuses")
