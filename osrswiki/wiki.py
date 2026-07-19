"""OSRS Wiki client — the main high-level interface.

Combines the low-level :class:`ApiClient`, the :class:`BucketClient`
structured-data client, and the wikitext/HTML parsers to provide a
clean, LLM-friendly API for reading the Old School RuneScape wiki.

Data-source strategy:

- **Bucket first** for structured data (drops, drop sources, item and
  monster stats): one HTTP call, typed values, per-version rows, no
  parsing. HTML/wikitext parsing remains as fallback and for things
  buckets don't model (sections, prose, arbitrary tables).
- **Redirects are followed** everywhere — ``item("D scim")`` works.
- **API errors raise** (:class:`ApiError`/:class:`PageNotFound`) instead
  of silently returning empty results, and are never cached.
"""

from __future__ import annotations

import html as html_lib
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .bucket import BucketClient, BucketQuery
from .client import DEFAULT_CACHE_TTL, ApiClient, ApiError, PageNotFound, WikiError
from .extractors import (
    DropEntry,
    DropSource,
    drop_entry_from_bucket_row,
    drop_source_from_bucket_row,
    extract_drop_sources,
    extract_drops_from_table,
    parse_bonuses,
    parse_drops_wikitext,
    parse_infobox,
    parse_item,
    parse_monster,
    parse_quest,
)
from .tables import Table, filter_tables, parse_references, parse_tables


# ═══════════════════════════════════════════════════════════════════
# Page metadata
# ═══════════════════════════════════════════════════════════════════


@dataclass
class SectionInfo:
    """A single section of a wiki page."""

    index: int
    name: str
    anchor: str
    level: int
    #: Number of content tables directly under this section (0 if unknown).
    table_count: int = 0
    #: Indices of immediate child sections (by level), document order.
    children: list[int] = field(default_factory=list)


@dataclass
class PageInfo:
    """Structured overview of a wiki page for discovery."""

    title: str
    pageid: int
    sections: list[SectionInfo]
    tables_in_sections: dict[str, int]
    table_count: int
    infobox_templates: list[str]
    categories: list[str]
    intro: str
    is_disambiguation: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "pageid": self.pageid,
            "sections": [
                {
                    "index": s.index,
                    "name": s.name,
                    "anchor": s.anchor,
                    "level": s.level,
                    "table_count": s.table_count,
                    "children": s.children,
                }
                for s in self.sections
            ],
            "table_count": self.table_count,
            "tables_in_sections": self.tables_in_sections,
            "infobox_templates": self.infobox_templates,
            "categories": self.categories,
            "is_disambiguation": self.is_disambiguation,
            "intro": self.intro,
        }

    def __str__(self) -> str:
        lines = [f"# {self.title} (pageid={self.pageid})"]
        if self.is_disambiguation:
            lines.append("**Disambiguation page** — links to multiple specific pages.")
        if self.intro:
            lines.append("")
            lines.append(self.intro[:400])
        lines.append("")
        lines.append(f"**Sections ({len(self.sections)}):**")
        by_index = {s.index: s for s in self.sections}
        for s in self.sections:
            indent = "  " * max(0, s.level - 2)
            meta = []
            if s.table_count:
                meta.append(f"{s.table_count} table(s)")
            kids = [by_index[c].name for c in s.children if c in by_index]
            if kids:
                meta.append("children: " + ", ".join(kids))
            suffix = f"  ({'; '.join(meta)})" if meta else ""
            lines.append(f"  {indent}- [{s.index}] {s.name}{suffix}")
        lines.append(f"**Tables:** {self.table_count}")
        if self.infobox_templates:
            lines.append(f"**Infoboxes:** {', '.join(self.infobox_templates)}")
        if self.categories:
            lines.append(f"**Categories:** {', '.join(self.categories[:8])}")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════
# Wiki client
# ═══════════════════════════════════════════════════════════════════


class Wiki:
    """High-level OSRS Wiki client.

    All methods cache by default (1-hour TTL). Pass ``cached=False`` to
    force a fresh network fetch.
    """

    def __init__(
        self,
        cache_dir: str | Path | None = None,
        cache_ttl: float = DEFAULT_CACHE_TTL,
    ) -> None:
        self.api = ApiClient(cache_dir=cache_dir, cache_ttl=cache_ttl)
        self.bucket = BucketClient(self.api)

    # ── Error adaptation ────────────────────────────────────────

    def _page_call(self, params: dict[str, Any], title: str, *, cached: bool = True) -> Any:
        """API call that converts ``missingtitle`` errors to PageNotFound."""
        try:
            return self.api.get(params, cached=cached)
        except ApiError as e:
            if e.code in ("missingtitle", "invalidtitle"):
                raise PageNotFound(title) from e
            raise

    # ── Search & resolve ────────────────────────────────────────

    def search(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Search the wiki. Returns ``[{title, pageid, snippet, wordcount, timestamp}]``."""
        data = self.api.get({
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": limit,
            "srprop": "snippet|wordcount|timestamp",
        })
        results = data.get("query", {}).get("search", [])
        return [
            {
                "title": r["title"],
                "pageid": r["pageid"],
                "snippet": _strip_html(r.get("snippet", "")),
                "wordcount": r.get("wordcount", 0),
                "timestamp": r.get("timestamp", ""),
            }
            for r in results
        ]

    def resolve(self, query: str) -> str:
        """Fuzzy search and return the best matching *canonical* page title.

        The result is canonicalized through the wiki's redirect table, so
        it can be passed straight to :meth:`item`, :meth:`monster`, etc.
        """
        results = self.search(query, limit=5)
        if not results:
            raise WikiError(f"No wiki pages found for {query!r}")
        q = query.lower().strip()
        for r in results:
            if r["title"].lower() == q:
                return self.canonicalize(r["title"])
        # Prefer results whose title contains every query word.
        qwords = set(q.split())
        for r in results:
            if qwords.issubset(set(r["title"].lower().split())):
                return self.canonicalize(r["title"])
        return self.canonicalize(results[0]["title"])

    def canonicalize(self, title: str) -> str:
        """Return the canonical title (following redirects/normalization)."""
        data = self.api.get({
            "action": "query",
            "prop": "info",
            "titles": title,
            "redirects": "1",
        })
        query = data.get("query", {})
        for redir in query.get("redirects", []):
            return redir.get("to", title)
        for norm in query.get("normalized", []):
            return norm.get("to", title)
        return title

    # ── Combined parse fetch ────────────────────────────────────

    def _parse_full(self, title: str, *, cached: bool = True) -> dict[str, Any]:
        """One ``action=parse`` call returning sections+text+categories+wikitext.

        All page-level accessors (sections/html/wikitext/page_info) draw
        from this single cached response — a page costs one network call,
        not four. Section-scoped fetches still use their own calls.
        """
        data = self._page_call({
            "action": "parse",
            "prop": "sections|text|categories|wikitext",
            "page": title,
            "redirects": "1",
            "disabletoc": "1",
            "disablelimitreport": "1",
            "disableeditsection": "1",
        }, title, cached=cached)
        return data.get("parse", {})

    @staticmethod
    def _star(value: Any) -> str:
        """Read a formatversion=1 ``{"*": content}`` wrapper (or plain str)."""
        if isinstance(value, dict):
            return str(value.get("*", ""))
        return str(value or "")

    # ── Raw accessors ───────────────────────────────────────────

    def wikitext(
        self,
        title: str,
        section: int | str | None = None,
        *,
        occurrence: int | None = None,
        cached: bool = True,
    ) -> str:
        """Get raw wikitext for a page or section.

        ``section`` may be a numeric index (1-based, as the API uses) or a
        section name (resolved via :meth:`section_index`).

        If multiple sections share ``section``'s name, pass ``occurrence``
        (1-based, in document order) to pick which one; otherwise a
        warning is emitted and the first match is used. Use
        :meth:`section_indices` to discover duplicates.
        """
        if section is None:
            return self._star(self._parse_full(title, cached=cached).get("wikitext", ""))
        params: dict[str, Any] = {
            "action": "parse",
            "prop": "wikitext",
            "page": title,
            "redirects": "1",
            "formatversion": "2",
        }
        params["section"] = self._resolve_section(
            title, section, occurrence=occurrence, cached=cached
        )
        data = self._page_call(params, title, cached=cached)
        return data.get("parse", {}).get("wikitext", "")

    def html(
        self,
        title: str,
        section: int | str | None = None,
        *,
        occurrence: int | None = None,
        cached: bool = True,
    ) -> str:
        """Get fully rendered HTML for a page or section.

        See :meth:`wikitext` for the ``occurrence`` disambiguation behavior
        when section names are duplicated.
        """
        if section is None:
            return self._star(self._parse_full(title, cached=cached).get("text", ""))
        params: dict[str, Any] = {
            "action": "parse",
            "prop": "text",
            "page": title,
            "redirects": "1",
            "formatversion": "2",
            "disabletoc": "1",
            "disablelimitreport": "1",
            "disableeditsection": "1",
        }
        params["section"] = self._resolve_section(
            title, section, occurrence=occurrence, cached=cached
        )
        data = self._page_call(params, title, cached=cached)
        return data.get("parse", {}).get("text", "")

    def _resolve_section(
        self,
        title: str,
        section: int | str,
        *,
        occurrence: int | None = None,
        cached: bool = True,
    ) -> int:
        if isinstance(section, int):
            return section
        matches = self._matching_sections(title, section, cached=cached)
        if not matches:
            raise WikiError(f"Section {section!r} not found on {title!r}")
        if len(matches) > 1:
            if occurrence is not None:
                i = occurrence - 1 if occurrence > 0 else occurrence
                if not (0 <= i < len(matches)):
                    raise WikiError(
                        f"occurrence {occurrence} out of range for section "
                        f"{section!r} on {title!r} ({len(matches)} matches)"
                    )
                return matches[i].index
            # Ambiguous name without occurrence: warn and return the first
            # match so callers that legitimately want the first duplicate
            # keep working; the warning names the indices for targeting.
            warnings.warn(
                f"Section {section!r} is ambiguous on {title!r}: "
                f"{len(matches)} sections share that name "
                f"(indices {[m.index for m in matches]}); returning the "
                f"first. Pass occurrence=N (1-based, document order) or a "
                f"numeric section index to target a specific one; use "
                f"section_indices({section!r}) to list them.",
                stacklevel=3,
            )
        return matches[0].index

    # ── Sections ───────────────────────────────────────────────

    def sections(self, title: str, *, cached: bool = True) -> list[SectionInfo]:
        """List the sections of a page.

        Transcluded/template sections sometimes have non-integer indices
        (e.g. ``"T-1"``); these are skipped to keep ``index`` a stable int
        that can be passed back to the MediaWiki ``section=`` parameter.
        """
        parsed = self._parse_full(title, cached=cached)
        secs = parsed.get("sections", [])
        result: list[SectionInfo] = []
        for s in secs:
            raw_index = s.get("index", "")
            try:
                idx = int(raw_index)
            except (ValueError, TypeError):
                # Transcluded sections ("T-1") can't be fetched by index.
                continue
            result.append(SectionInfo(
                index=idx,
                name=s.get("line", ""),
                anchor=s.get("anchor", ""),
                level=int(s.get("level", 2)),
            ))
        return result

    def section_index(
        self,
        title: str,
        name: str,
        *,
        occurrence: int | None = None,
        cached: bool = True,
    ) -> int | None:
        """Find the numeric index of a section by name (case-insensitive).

        Returns the first match when several sections share ``name`` unless
        ``occurrence`` (1-based, in document order) is given; returns ``None``
        if nothing matches. To see *all* matches for a duplicated name, use
        :meth:`section_indices`.
        """
        matches = self._matching_sections(title, name, cached=cached)
        if not matches:
            return None
        if occurrence is not None:
            i = occurrence - 1 if occurrence > 0 else occurrence
            if 0 <= i < len(matches):
                return matches[i].index
            return None
        return matches[0].index

    def section_indices(self, title: str, name: str, *, cached: bool = True) -> list[int]:
        """All numeric indices of sections matching ``name`` (case-insensitive).

        Useful for pages with duplicate section names (e.g. the four
        "Rewards" sections on every Achievement Diary page). Returns the
        indices in document order; empty list if nothing matches.
        """
        return [m.index for m in self._matching_sections(title, name, cached=cached)]

    def _matching_sections(
        self, title: str, name: str, *, cached: bool = True
    ) -> list[SectionInfo]:
        """Sections whose name matches (exact, then substring fallback)."""
        nl = name.lower().strip()
        exact = [s for s in self.sections(title, cached=cached) if s.name.lower() == nl]
        if exact:
            return exact
        return [
            s for s in self.sections(title, cached=cached)
            if nl in s.name.lower() or s.name.lower() in nl
        ]

    # ── Text extraction ─────────────────────────────────────────

    def intro(self, title: str, *, cached: bool = True) -> str:
        """Get the intro (lead) section as plain text."""
        data = self._page_call({
            "action": "query",
            "prop": "extracts",
            "explaintext": "1",
            "exintro": "1",
            "redirects": "1",
            "titles": title,
        }, title, cached=cached)
        for pid, page in data.get("query", {}).get("pages", {}).items():
            if pid == "-1":
                raise PageNotFound(title)
            return page.get("extract", "")
        raise PageNotFound(title)

    def extract(
        self,
        title: str,
        section: int | str | None = None,
        *,
        occurrence: int | None = None,
        cached: bool = True,
    ) -> str:
        """Get clean plain-text extract of a page or section.

        Without a section, returns the full page text. With a section
        (index or name), returns just that section's prose. The
        explaintext API omits tables — when a section's body is empty
        but the section contains tables, a marker string is returned
        pointing you to :meth:`tables`/:meth:`drops` instead of a
        misleading empty string.

        If ``section`` is a name shared by multiple sections, pass
        ``occurrence`` (1-based, in document order) or a numeric index;
        otherwise the first match is used with a warning.
        """
        full = self._full_extract(title, cached=cached)
        if section is None:
            return full
        idx = self._resolve_section(
            title, section, occurrence=occurrence, cached=cached
        )
        secs = self.sections(title, cached=cached)
        sections = self._split_extract(full, secs)
        entry = sections.get(idx)
        if entry is None:
            return ""
        body = entry[1]
        if not body.strip():
            # explaintext omits tables — an empty body often means a
            # table-only section. Check (costs one call) and say so.
            name = entry[0] or str(section)
            try:
                tabs = self.tables(title, section=idx, cached=cached)
            except WikiError:
                tabs = []
            if tabs:
                rows = sum(max(0, len(t.rows) - 1) for t in tabs)
                return (
                    f"[Section {name!r} has no prose — it contains "
                    f"{len(tabs)} table(s), ~{rows} data rows. Use "
                    f"tables({title!r}, section={idx}) or drops({title!r}) "
                    f"to read them.]"
                )
        return body

    def _full_extract(self, title: str, *, cached: bool = True) -> str:
        """Get the full page as plain text via the explaintext API."""
        data = self._page_call({
            "action": "query",
            "prop": "extracts",
            "explaintext": "1",
            "exsectionformat": "plain",
            "redirects": "1",
            "titles": title,
        }, title, cached=cached)
        for pid, page in data.get("query", {}).get("pages", {}).items():
            if pid == "-1":
                raise PageNotFound(title)
            return page.get("extract", "")
        raise PageNotFound(title)


    @staticmethod
    def _split_extract(
        full_text: str, section_list: list[SectionInfo]
    ) -> dict[int | None, tuple[str, str]]:
        """Split a full explaintext into ``{section_index: (name, body)}``.

        The intro (before the first section) is keyed under ``None`` as
        ``("", intro)``.

        Duplicate section names are disambiguated by searching for each
        header forward from the previous section's position, so every
        instance is captured.
        """
        if not section_list:
            return {None: ("", full_text.strip())}
        headers: list[tuple[int, str, int, int]] = []  # (index, name, name_start, body_start)
        search_from = 0
        for s in section_list:
            esc = re.escape(s.name)
            # Header line on its own line, preceded by blank line(s) or BOF.
            slice_ = full_text[search_from:]
            m = re.search(r"(?:\n\n|\A|\n)(" + esc + r")\n", slice_)
            if not m:
                # Header at end of text with no trailing newline.
                m = re.search(r"(?:\n\n|\A|\n)(" + esc + r")\s*$", slice_)
            if not m:
                continue
            name_start = search_from + m.start(1)
            body_start = search_from + m.end()
            headers.append((s.index, s.name, name_start, body_start))
            search_from = body_start
        if not headers:
            return {None: ("", full_text.strip())}
        result: dict[int | None, tuple[str, str]] = {
            None: ("", full_text[: headers[0][2]].strip())
        }
        for i, (idx, name, name_start, body_start) in enumerate(headers):
            end = headers[i + 1][2] if i + 1 < len(headers) else len(full_text)
            result[idx] = (name, full_text[body_start:end].strip())
        return result

    # ── Page info (discovery) ───────────────────────────────────

    def page_info(self, title: str, *, cached: bool = True) -> PageInfo:
        """Get a structured overview of a page: sections, tables, infoboxes, intro.

        Costs two network calls (one combined ``parse``, one combined
        ``query``) the first time; fully cached after.
        """
        parsed = self._parse_full(title, cached=cached)
        secs = self.sections(title, cached=cached)
        cats = [
            c.get("*", c.get("title", ""))
            for c in parsed.get("categories", [])
            if c.get("*") or c.get("title")
        ]
        html = self._star(parsed.get("text", ""))
        tables = parse_tables(html)
        tables_in_sections: dict[str, int] = {}
        per_section_counts: dict[str, int] = {}
        for t in tables:
            key = t.section or ""
            tables_in_sections[key] = tables_in_sections.get(key, 0) + 1
            per_section_counts[key] = per_section_counts.get(key, 0) + 1
        # Stamp per-section table counts and parent→child links.
        name_to_secs: dict[str, list[SectionInfo]] = {}
        for s in secs:
            name_to_secs.setdefault(s.name, []).append(s)
        for name, count in per_section_counts.items():
            for s in name_to_secs.get(name, []):
                s.table_count = count  # same-named sections share the count
        self._link_section_tree(secs)
        wt = self._star(parsed.get("wikitext", ""))
        infoboxes = _find_infobox_names(wt)
        info_data = self._page_call({
            "action": "query",
            "prop": "extracts|info",
            "explaintext": "1",
            "exintro": "1",
            "redirects": "1",
            "titles": title,
        }, title, cached=cached)
        pageid = 0
        intro = ""
        for pid, page in info_data.get("query", {}).get("pages", {}).items():
            if pid == "-1":
                raise PageNotFound(title)
            pageid = page.get("pageid", 0)
            intro = page.get("extract", "")
        is_disambig = any("disambiguation" in c.lower() for c in cats)
        return PageInfo(
            title=title,
            pageid=pageid,
            sections=secs,
            tables_in_sections=tables_in_sections,
            table_count=len(tables),
            infobox_templates=infoboxes,
            categories=cats,
            intro=intro,
            is_disambiguation=is_disambig,
        )

    @staticmethod
    def _link_section_tree(secs: list[SectionInfo]) -> None:
        """Populate ``children`` on each SectionInfo from heading levels."""
        stack: list[SectionInfo] = []
        for s in secs:
            while stack and stack[-1].level >= s.level:
                stack.pop()
            if stack:
                stack[-1].children.append(s.index)
            stack.append(s)

    # ── Tables ──────────────────────────────────────────────────

    def tables(
        self,
        title: str,
        *,
        section: int | str | None = None,
        occurrence: int | None = None,
        caption: str | None = None,
        css_class: str | None = None,
        drop_tables_only: bool = False,
        include_navboxes: bool = False,
        cached: bool = True,
    ) -> list[Table]:
        """Parse content tables from a page's rendered HTML.

        Navigation/notice boxes (``navbox``, ``messagebox``) and infobox
        layout tables are skipped by default — they're noise for content
        extraction. Pass ``include_navboxes=True`` to include them.

        Filter by ``section`` (name, case-insensitive), ``caption``
        (substring, case-insensitive), or ``css_class`` (substring).
        ``occurrence`` disambiguates duplicate section names (see
        :meth:`extract`).
        """
        if section is not None:
            html = self.html(
                title, section=section, occurrence=occurrence, cached=cached
            )
        else:
            html = self.html(title, cached=cached)
        tables = parse_tables(html, include_navboxes=include_navboxes)
        sec_name: str | None = None
        if isinstance(section, str):
            for s in self.sections(title, cached=cached):
                if s.name.lower() == section.lower():
                    sec_name = s.name
                    break
            if sec_name is None:
                sec_name = section
        return filter_tables(
            tables,
            section=sec_name if isinstance(section, str) else None,
            caption=caption,
            css_class=css_class,
            drop_tables_only=drop_tables_only,
        )

    # ── Infobox ─────────────────────────────────────────────────

    def infobox(self, title: str, template: str = "Infobox Item", *, cached: bool = True) -> dict[str, Any] | None:
        """Parse a specific infobox template from a page.

        Returns ``None`` if the template is not present.
        """
        wt = self.wikitext(title, cached=cached)
        return parse_infobox(wt, template)

    def infoboxes(self, title: str, *, cached: bool = True) -> dict[str, dict[str, Any]]:
        """Parse ALL infobox templates found on a page.

        Returns a ``{template_name: parsed_dict}`` mapping. Useful for pages
        whose infobox type isn't known in advance (e.g. ``Infobox Scenery``,
        ``Infobox Spell``, ``Infobox Music``, ``Infobox NPC``, …).
        """
        wt = self.wikitext(title, cached=cached)
        result: dict[str, dict[str, Any]] = {}
        for name in _find_infobox_names(wt):
            if name not in result:
                parsed = parse_infobox(wt, name)
                if parsed is not None:
                    result[name] = parsed
        return result

    # ── Quest ───────────────────────────────────────────────────

    def quest(self, title: str, *, cached: bool = True) -> dict[str, Any] | None:
        """Get structured quest data (requirements + rewards)."""
        wt = self.wikitext(title, cached=cached)
        return parse_quest(wt)

    # ── Monster ─────────────────────────────────────────────────

    def monster(self, title: str, *, cached: bool = True) -> dict[str, Any] | None:
        """Parse ``{{Infobox Monster}}`` from a monster page.

        For typed numeric stats straight from the data store, see
        :meth:`monster_data` (bucket ``infobox_monster``).
        """
        wt = self.wikitext(title, cached=cached)
        return parse_monster(wt)

    # ── Item ────────────────────────────────────────────────────

    def item(self, title: str, *, cached: bool = True) -> dict[str, Any] | None:
        """Parse ``{{Infobox Item}}`` from an item page.

        For typed values (``high_alchemy_value``, ``item_id``, ``weight``)
        straight from the data store, see :meth:`item_data`.
        """
        wt = self.wikitext(title, cached=cached)
        return parse_item(wt)

    def bonuses(self, title: str, *, cached: bool = True) -> dict[str, Any] | None:
        """Parse ``{{Infobox Bonuses}}`` (equipment combat stats)."""
        wt = self.wikitext(title, cached=cached)
        return parse_bonuses(wt)

    # ── Bucket: structured data ─────────────────────────────────

    def bucket_query(self, bucket_name: str) -> BucketQuery:
        """Start a raw Bucket query (escape hatch). See :mod:`osrswiki.bucket`.

        Known buckets: ``dropsline``, ``infobox_item``, ``infobox_monster``
        (field names in :data:`osrswiki.bucket.BUCKET_SCHEMAS`).
        """
        return self.bucket.query(bucket_name)

    def bucket_run(self, lua_query: str, *, cached: bool = True) -> list[dict[str, Any]]:
        """Run a raw Bucket Lua expression ending in ``.run()``."""
        return self.bucket.run(lua_query, cached=cached)

    def item_data(self, title: str, *, cached: bool = True) -> list[dict[str, Any]]:
        """Typed item data from the ``infobox_item`` bucket (one row per version).

        Fields include ``item_name``, ``item_id``, ``high_alchemy_value``
        (the ironman-realizable value), ``value``, ``weight``, ``tradeable``,
        ``is_members_only``, ``buy_limit``, ``quest``, ``league_region``.
        Empty list if the page has no item infobox.
        """
        rows = self.bucket.query("infobox_item").where("page_name", title).select(
            "page_name", "page_name_sub", "item_name", "item_id",
            "high_alchemy_value", "value", "weight", "tradeable",
            "is_members_only", "buy_limit", "quest", "league_region",
            "examine", "version_anchor",
        ).run(cached=cached)
        return rows

    def monster_data(self, title: str, *, cached: bool = True) -> list[dict[str, Any]]:
        """Typed monster stats from the ``infobox_monster`` bucket (per version).

        Fields include ``combat_level``, ``hitpoints``, ``slayer_level``,
        ``slayer_experience``, ``attack_level``, ``strength_level``,
        ``defence_level``, ``magic_level``, ``ranged_level``, ``max_hit``,
        ``attack_speed``, ``attribute``, ``slayer_category``, ``size``.
        """
        rows = self.bucket.query("infobox_monster").where("page_name", title).select(
            "page_name", "page_name_sub", "name", "combat_level", "hitpoints",
            "slayer_level", "slayer_experience", "attack_level",
            "strength_level", "defence_level", "magic_level", "ranged_level",
            "max_hit", "attack_speed", "attack_style", "attribute",
            "slayer_category", "size", "is_members_only", "examine",
        ).run(cached=cached)
        return rows

    # ── Drops ───────────────────────────────────────────────────

    def drops(
        self,
        title: str,
        section: int | str | None = None,
        *,
        occurrence: int | None = None,
        version: str | None = None,
        cached: bool = True,
    ) -> list[dict[str, Any]]:
        """Get monster drop table entries.

        **Data source:** without a ``section``, entries come from the
        ``dropsline`` bucket — one call for the whole page, typed values,
        per-version rows, and every entry carries ``high_alch`` (per-unit
        alch value — what an ironman realizes; GE price is not available
        from the bucket). With a ``section``, entries come from the
        rendered HTML tables (sections are a page-layout concept buckets
        don't model) and include GE ``price`` where the table has it.

        Each entry carries provenance: ``version`` + ``drop_type``
        (``combat``/``thieving``/…) + ``league_region`` (bucket path) or
        ``section``/``table_caption`` (HTML path).

        Pass ``version`` (e.g. ``"Catacombs of Kourend"``) to keep only
        one monster version's drops (bucket path). **Important:** on
        multi-version monsters the unfiltered result contains one full
        drop table per version — feeding it straight to
        ``osrs_math.expected_gp``/``expected_over_kills`` double-counts.
        Filter to a single version (or section) before doing kill math.

        Common fields: ``name``, ``quantity`` (+ ``quantity_min/max/noted``),
        ``rarity`` (display), ``rarity_fraction`` (canonical, comma-free),
        ``rolls``/``per_roll_fraction``/``per_roll_percent``, ``high_alch``.
        """
        if section is None:
            entries = self._drops_bucket(title, cached=cached)
            if entries:
                if version is not None:
                    entries = [
                        e for e in entries
                        if (e.version or "").lower() == version.lower()
                    ]
                return [e.to_dict() for e in entries]
            # No bucket rows — pages whose tables aren't DropsLine-based.
            # Fall through to HTML parsing.
        entries = self._drops_html(
            title, section=section, occurrence=occurrence, cached=cached
        )
        if version is not None:
            # HTML path has no version info; section names often carry it
            # (e.g. "Wilderness Slayer Cave"). Best-effort filter.
            entries = [
                e for e in entries
                if not e.section or version.lower() in e.section.lower()
            ]
        return [e.to_dict() for e in entries]

    def _drops_bucket(self, title: str, *, cached: bool = True) -> list[DropEntry]:
        rows = self.bucket.query("dropsline").where("page_name", title).select(
            "page_name", "page_name_sub", "item_name", "drop_json", "rare_drop_table",
        ).limit(5000).run(cached=cached)
        entries: list[DropEntry] = []
        for row in rows:
            entry = drop_entry_from_bucket_row(row)
            if entry is not None:
                entries.append(entry)
        return entries

    def _drops_html(
        self,
        title: str,
        *,
        section: int | str | None = None,
        occurrence: int | None = None,
        cached: bool = True,
    ) -> list[DropEntry]:
        if section is not None:
            html = self.html(
                title, section=section, occurrence=occurrence, cached=cached
            )
        else:
            html = self.html(title, cached=cached)
        # Citations/footnotes live at page level (the References section),
        # not per-section, so resolve them from the full page HTML.
        full_html = html if section is None else self.html(title, cached=cached)
        references = parse_references(full_html)
        tables = parse_tables(html)
        results: list[DropEntry] = []
        for t in tables:
            if not t.is_drop_table:
                continue
            # Drop-source tables (item pages) have a "Source" column; skip them.
            if any("source" in h.lower() for h in t.headers):
                continue
            results.extend(extract_drops_from_table(t, references))
        if not results:
            # Fallback: parse {{DropsLine}} from wikitext (same entry schema).
            wt = (
                self.wikitext(
                    title, section=section, occurrence=occurrence, cached=cached
                )
                if section
                else self.wikitext(title, cached=cached)
            )
            sec_name = section if isinstance(section, str) else None
            dicts = parse_drops_wikitext(wt, sec_name)
            return [_drop_entry_from_dict(d) for d in dicts]
        return results

    # ── Drop sources ───────────────────────────────────────────

    def drop_sources(
        self,
        title: str,
        *,
        include_rdt: bool = True,
        cached: bool = True,
    ) -> list[dict[str, Any]]:
        """Get everywhere an item drops from.

        **Data source:** the ``dropsline`` bucket (one call), which knows
        *every* DropsLine on the wiki — including Rare Drop Table and Gem
        Drop Table entries. RDT/GDT-sourced rows are labeled
        ``via_rare_drop_table: True`` and included by default; pass
        ``include_rdt=False`` for direct sources only. Falls back to the
        item page's rendered ``{{Drop sources}}`` table (direct sources
        only) when the bucket has no rows.

        Returns ``[{source, version, level, quantity, rarity,
        rarity_fraction, league_region, drop_type, via_rare_drop_table}]``.
        """
        rows = self.bucket.query("dropsline").where("item_name", title).select(
            "page_name", "page_name_sub", "item_name", "drop_json", "rare_drop_table",
        ).limit(5000).run(cached=cached)
        sources: list[DropSource] = []
        for row in rows:
            src = drop_source_from_bucket_row(row)
            if src is not None:
                sources.append(src)
        if sources:
            if not include_rdt:
                sources = [s for s in sources if not s.via_rare_drop_table]
            # Direct sources first, RDT-sourced after.
            sources.sort(key=lambda s: bool(s.via_rare_drop_table))
            return [s.to_dict() for s in sources]
        html = self.html(title, cached=cached)
        return [s.to_dict() for s in extract_drop_sources(html)]

    # ── Subpages & discovery ───────────────────────────────────

    def subpages(self, title: str, *, cached: bool = True) -> list[str]:
        """List subpages of a page via the allpages API."""
        data = self.api.get({
            "action": "query",
            "list": "allpages",
            "apprefix": title + "/",
            "aplimit": 500,
            "apnamespace": 0,
        }, cached=cached)
        return [p["title"] for p in data.get("query", {}).get("allpages", [])]

    def category_members(
        self, category: str, *, limit: int = 100, cached: bool = True
    ) -> list[str]:
        """List pages in a category (e.g. ``"Money making guides"``).

        ``Category:`` prefix optional. Powerful discovery primitive:
        ``Category:Monsters``, ``Category:Quests``, ``Category:Items``.
        """
        cat = category if category.lower().startswith("category:") else "Category:" + category
        data = self.api.get({
            "action": "query",
            "list": "categorymembers",
            "cmtitle": cat,
            "cmlimit": min(limit, 500),
            "cmnamespace": 0,
        }, cached=cached)
        return [m["title"] for m in data.get("query", {}).get("categorymembers", [])]

    def backlinks(
        self, title: str, *, limit: int = 100, cached: bool = True
    ) -> list[str]:
        """Pages that link to ``title`` ("what points here?")."""
        data = self.api.get({
            "action": "query",
            "list": "backlinks",
            "bltitle": title,
            "bllimit": min(limit, 500),
            "blnamespace": 0,
        }, cached=cached)
        return [b["title"] for b in data.get("query", {}).get("backlinks", [])]

    def embedded_in(
        self, template: str, *, limit: int = 100, cached: bool = True
    ) -> list[str]:
        """Pages transcluding a template ("every page with Infobox Monster").

        ``Template:`` prefix optional.
        """
        tmpl = template if template.lower().startswith("template:") else "Template:" + template
        data = self.api.get({
            "action": "query",
            "list": "embeddedin",
            "eititle": tmpl,
            "eilimit": min(limit, 500),
            "einamespace": 0,
        }, cached=cached)
        return [e["title"] for e in data.get("query", {}).get("embeddedin", [])]


def _drop_entry_from_dict(d: dict[str, Any]) -> DropEntry:
    """Rebuild a DropEntry from its dict form (wikitext fallback path)."""
    entry = DropEntry()
    entry.name = d.get("name", "")
    entry.quantity = d.get("quantity", "")
    entry.rarity = d.get("rarity", "")
    entry.rarity_fraction = d.get("rarity_fraction")
    entry.rarity_percent = d.get("rarity_percent")
    entry.rolls = d.get("rolls")
    entry.per_roll_fraction = d.get("per_roll_fraction")
    entry.per_roll_percent = d.get("per_roll_percent")
    entry.quantity_min = d.get("quantity_min")
    entry.quantity_max = d.get("quantity_max")
    entry.quantity_noted = d.get("quantity_noted", False)
    entry.notes = d.get("notes")
    return entry


# ═══════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════

_RE_TAG = re.compile(r"<[^>]+>")
_RE_EDIT_SECTION = re.compile(r'<span class="mw-editsection">.*?</span>', re.DOTALL)
_RE_WS = re.compile(r"\s+")


def _find_infobox_names(wikitext: str) -> list[str]:
    """Find all ``{{Infobox ...}}`` template names in wikitext.

    Infobox names can be multi-word (e.g. ``Infobox Combat Achievement``),
    so we capture from ``{{Infobox`` up to the first ``|``, ``}``, or newline.
    """
    names: list[str] = []
    for m in re.finditer(r"\{\{(Infobox\s+[^|}\n\r]+)", wikitext):
        name = m.group(1).strip()
        # Collapse internal whitespace runs.
        name = re.sub(r"\s+", " ", name)
        if name not in names:
            names.append(name)
    return names


def _strip_html(text: str) -> str:
    text = _RE_EDIT_SECTION.sub("", text)
    text = _RE_TAG.sub(" ", text)
    text = html_lib.unescape(text)
    text = _RE_WS.sub(" ", text)
    return text.strip()
