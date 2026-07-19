"""Fault-tolerant HTML table parser for rendered wiki content.

The OSRS wiki renders tables server-side via ``action=parse&prop=text``,
so all template values (``{{#expr}}``, ``{{GEP}}``, ``{{Coins}}``) are
fully resolved. This parser turns those rendered ``<table>`` elements
into clean :class:`Table` objects with:

- colspan/rowspan handling (sparse column-index model)
- per-cell data attributes (``data-sort-value``, ``data-drop-fraction``)
- per-cell citation targets (``cite_note`` hrefs → :attr:`Cell.ref_ids`)
- section association via heading tracking
- nested-table depth tracking (a ``<table>`` inside a cell no longer
  corrupts the enclosing table — its text flattens into the cell)
- members/free-to-play marker suppression (``<sub>`` content like the
  ``(m)`` in ``Iron bolts(m)`` never reaches cell text)
- automatic skipping of infobox/layout/navbox tables
- markdown and dict serialization for LLM consumption
"""

from __future__ import annotations

import html as html_lib
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

# ═══════════════════════════════════════════════════════════════════
# Data model
# ═══════════════════════════════════════════════════════════════════


@dataclass
class Cell:
    """A single table cell with its text and raw HTML attributes."""

    text: str = ""
    attrs: dict[str, str] = field(default_factory=dict)
    #: Citation reference ids captured from ``<a href="#cite_note-N">``
    #: links inside the cell (e.g. ``"1"``, ``"dagger_2"``). Resolve
    #: against :func:`parse_references` output.
    ref_ids: list[str] = field(default_factory=list)

    @property
    def sort_value(self) -> str | None:
        return self.attrs.get("data-sort-value")

    @property
    def drop_fraction(self) -> str | None:
        return self.attrs.get("data-drop-fraction")

    @property
    def drop_percent(self) -> str | None:
        return self.attrs.get("data-drop-percent")


# CSS-class substrings that mark non-content tables (navigation/notice boxes).
# These are skipped by default in parse_tables() but can be opted into via
# include_navboxes=True.
_NAVBOX_CLASSES = ("navbox", "messagebox", "navigation-not-searchable", "vertical-navbox")


@dataclass
class Table:
    """A parsed HTML table ready for LLM-friendly serialization."""

    rows: list[list[Cell]] = field(default_factory=list)
    caption: str | None = None
    section: str | None = None
    css_class: str | None = None
    is_drop_table: bool = False
    is_navbox: bool = False

    @property
    def headers(self) -> list[str]:
        """Header labels from the first row (if it consists of ``<th>`` cells)."""
        if not self.rows:
            return []
        first = self.rows[0]
        if any(c.attrs.get("_is_header") for c in first):
            return [c.text for c in first]
        return []

    @property
    def data_rows(self) -> list[list[Cell]]:
        """All rows except a leading header row."""
        if not self.rows:
            return []
        first = self.rows[0]
        if any(c.attrs.get("_is_header") for c in first):
            return self.rows[1:]
        return self.rows

    def to_dicts(self) -> list[dict[str, str]]:
        """Rows as dicts keyed by header text. Falls back to column indices.

        Duplicate header names are suffixed (``price``, ``price_2``) so
        no column silently overwrites another.
        """
        headers = self.headers
        if headers:
            cleaned = self._dedupe([self._normalize_header(h) for h in headers])
            result = []
            for row in self.data_rows:
                d: dict[str, str] = {}
                for i, cell in enumerate(row):
                    key = cleaned[i] if i < len(cleaned) else f"col{i}"
                    d[key] = cell.text
                result.append(d)
            return result
        return [{f"col{i}": cell.text for i, cell in enumerate(row)} for row in self.rows]

    def to_markdown(self, *, max_col_width: int | None = 120) -> str:
        """Render as a GitHub-flavored markdown table.

        Cells longer than ``max_col_width`` are truncated with an ellipsis
        (``…``) for compact display. Pass ``max_col_width=None`` to disable
        truncation, or use :meth:`to_dicts` / read ``cell.text`` directly
        when you need the full untruncated cell content.
        """
        text_rows = [[c.text for c in row] for row in self.rows]
        if not text_rows:
            return ""
        has_header = bool(self.headers)
        if has_header:
            header = text_rows[0]
            body = text_rows[1:]
        else:
            ncols = max(len(r) for r in text_rows)
            header = [f"Col {i}" for i in range(ncols)]
            body = text_rows
        ncols = max(len(header), max((len(r) for r in body), default=0))
        header = header + [""] * (ncols - len(header))
        body = [r + [""] * (ncols - len(r)) for r in body]

        def _trunc(s: str) -> str:
            s = s.replace("|", "\\|").replace("\n", " ")
            if max_col_width is None or len(s) <= max_col_width:
                return s
            return s[: max_col_width - 1] + "…"

        lines = ["| " + " | ".join(_trunc(h) for h in header) + " |"]
        lines.append("| " + " | ".join("---" for _ in header) + " |")
        for row in body:
            lines.append("| " + " | ".join(_trunc(c) for c in row) + " |")
        return "\n".join(lines)

    def to_str(self, *, fmt: str = "markdown") -> str:
        if fmt == "markdown":
            return self.to_markdown()
        if fmt == "json":
            import json

            return json.dumps(self.to_dicts(), indent=2, ensure_ascii=False)
        raise ValueError(f"Unknown format: {fmt}")

    @staticmethod
    def _normalize_header(h: str) -> str:
        h = h.strip().lower()
        h = re.sub(r"[^a-z0-9]+", "_", h).strip("_")
        return h or "col"

    @staticmethod
    def _dedupe(names: list[str]) -> list[str]:
        """Suffix repeated header names: ``price, price_2, price_3``."""
        seen: dict[str, int] = {}
        out: list[str] = []
        for n in names:
            if n in seen:
                seen[n] += 1
                out.append(f"{n}_{seen[n]}")
            else:
                seen[n] = 1
                out.append(n)
        return out


# ═══════════════════════════════════════════════════════════════════
# Parser
# ═══════════════════════════════════════════════════════════════════

_RE_WS = re.compile(r"\s+")


def _strip_html(text: str) -> str:
    """Strip any residual HTML tags, decode entities, collapse whitespace.

    Cell/heading/caption text reaches here having been accumulated from
    character data only (tags never enter the text stream), so this is
    mostly a safety net plus whitespace normalizer.
    """
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = _RE_WS.sub(" ", text)
    return text.strip()


#: Matches citation anchor hrefs: ``#cite_note-1``, ``#cite_note-dagger_2``.
_RE_CITE_HREF = re.compile(r"#cite_note-(.+)$")


class _TableParser(HTMLParser):
    """Parse ``<table>`` elements from rendered wiki HTML into :class:`Table`.

    Uses a sparse ``{column_index: Cell}`` model per row so colspan and
    rowspan (including overlapping rowspans) resolve naturally.

    ``<table>`` elements nested inside a cell are depth-tracked: their
    tags are ignored and their text content flattens into the enclosing
    cell, so a nested table can no longer truncate the outer table or
    inject phantom rows.
    """

    def __init__(self, *, include_navboxes: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self._include_navboxes = include_navboxes
        self.tables: list[Table] = []
        self._stack: list[Table] = []
        self._skip: bool = False  # skipping an infobox/navbox layout table
        self._skip_depth: int = 0  # <table> depth inside a skipped table
        self._nest_depth: int = 0  # <table> depth inside the current table
        # Current row.
        self._row: dict[int, Cell] | None = None
        self._col_idx: int = 0
        # rowspan tracking: column -> (remaining_rows, cell)
        self._rowspans: dict[int, tuple[int, Cell]] = {}
        # Current cell.
        self._in_cell: bool = False
        self._cell_parts: list[str] = []
        self._cell_attrs: dict[str, str] = {}
        self._cell_refs: list[str] = []
        self._colspan: int = 1
        self._cell_rowspan: int = 1
        self._is_header_cell: bool = False
        # Section / caption tracking.
        self._section: str | None = None
        self._heading_parts: list[str] = []
        self._in_heading: bool = False
        self._caption_parts: list[str] = []
        self._in_caption: bool = False
        # Suppress edit-section link noise.
        self._edit_depth: int = 0
        # Suppress <sub> content — the wiki's members/free-to-play item
        # markers ("(m)", "(f)") are <sub title="...">(m)</sub> and must
        # not pollute cell text. <sup> (citation markers) is kept.
        self._sub_depth: int = 0

    @property
    def _current(self) -> Table | None:
        return self._stack[-1] if self._stack else None

    def _next_free_col(self) -> int:
        col = self._col_idx
        while col in (self._row or {}) or col in self._rowspans:
            col += 1
        return col

    def _flush_cell(self) -> None:
        if not self._in_cell or self._row is None:
            return
        text = _strip_html("".join(self._cell_parts))
        cell = Cell(text=text, attrs=dict(self._cell_attrs), ref_ids=list(self._cell_refs))
        cell.attrs["_is_header"] = "1" if self._is_header_cell else ""
        col = self._next_free_col()
        for offset in range(self._colspan):
            idx = col + offset
            self._row[idx] = cell
            if self._cell_rowspan > 1:
                self._rowspans[idx] = (self._cell_rowspan, cell)
        self._col_idx = col + self._colspan
        self._in_cell = False
        self._cell_parts = []
        self._cell_attrs = {}
        self._cell_refs = []
        self._colspan = 1
        self._cell_rowspan = 1
        self._is_header_cell = False

    def _flush_row(self) -> None:
        if self._row is None or self._current is None:
            return
        ncols = max(self._row) + 1 if self._row else 0
        # Include trailing rowspan cells that extend beyond written cells.
        for idx in self._rowspans:
            ncols = max(ncols, idx + 1)
        row_list = [self._row.get(i, Cell()) for i in range(ncols)]
        self._current.rows.append(row_list)
        self._row = None
        self._col_idx = 0
        # Decrement rowspan counters.
        new_state: dict[int, tuple[int, Cell]] = {}
        for idx, (remaining, cell) in self._rowspans.items():
            if remaining > 1:
                new_state[idx] = (remaining - 1, cell)
        self._rowspans = new_state

    # ── start tags ─────────────────────────────────────────────

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k: (v or "") for k, v in attrs}

        if tag in ("h2", "h3", "h4", "h5", "h6"):
            self._in_heading = True
            self._heading_parts = []
            return

        if tag == "span" and "mw-editsection" in d.get("class", "").split():
            self._edit_depth = 1
            return
        if self._edit_depth:
            self._edit_depth += 1
            return

        if tag == "sub":
            self._sub_depth += 1
            return

        # Inside a nested table: ignore ALL its structure (rows, cells,
        # captions). Its text still flattens into the current cell via
        # handle_data. Deeper nestings keep incrementing the depth.
        if self._nest_depth > 0:
            if tag == "table":
                self._nest_depth += 1
            return

        if tag == "caption":
            self._in_caption = True
            self._caption_parts = []
            return

        if tag == "table":
            # A table inside a skipped (infobox/navbox) table: stay skipped.
            if self._skip:
                self._skip_depth += 1
                return
            # A table nested inside the current table: ignore the element
            # boundary; the nested table's text flattens into the cell.
            if self._stack:
                self._nest_depth += 1
                return
            css = d.get("class", "")
            if "infobox" in css:
                self._skip = True
                self._skip_depth = 1
                return
            is_navbox = any(nc in css for nc in _NAVBOX_CLASSES)
            if is_navbox and not self._include_navboxes:
                self._skip = True
                self._skip_depth = 1
                return
            table = Table(
                section=self._section,
                css_class=css,
                is_drop_table="item-drops" in css,
                is_navbox=is_navbox,
            )
            self._stack.append(table)
            self._rowspans = {}
            self._nest_depth = 0
            return

        if self._edit_depth or self._skip:
            return
        if not self._stack or self._current is None:
            return

        if tag == "br" and self._in_cell:
            self._cell_parts.append(" ")
            return

        if tag == "tr":
            self._flush_cell()
            self._flush_row()
            self._row = {}
            self._col_idx = 0
            # Pre-fill cells carried over from active rowspans.
            for col in sorted(self._rowspans):
                _, cell = self._rowspans[col]
                self._row[col] = cell
            return

        if tag in ("td", "th"):
            self._flush_cell()
            self._in_cell = True
            self._cell_parts = []
            self._cell_attrs = dict(d)
            self._cell_refs = []
            self._colspan = int(d.get("colspan", "1") or "1")
            self._cell_rowspan = int(d.get("rowspan", "1") or "1")
            self._is_header_cell = tag == "th"
            return

        # Inside a cell: capture data-* attributes from nested elements
        # (e.g. <span data-drop-fraction="1/512">) and citation targets
        # from <a href="#cite_note-N"> (works for numeric [1] and named
        # [d 1] markers alike — the href is the ground truth).
        if self._in_cell:
            if tag == "a":
                href = d.get("href", "")
                m = _RE_CITE_HREF.search(href)
                if m:
                    ref_id = html_lib.unescape(m.group(1))
                    if ref_id not in self._cell_refs:
                        self._cell_refs.append(ref_id)
            for k, v in d.items():
                if k.startswith("data-") and k not in self._cell_attrs:
                    self._cell_attrs[k] = v
            return

    def handle_endtag(self, tag: str) -> None:
        if self._edit_depth:
            self._edit_depth -= 1
            return

        if tag == "sub":
            self._sub_depth = max(0, self._sub_depth - 1)
            return

        # Closing a nested table: only the </table> boundary matters.
        if self._nest_depth > 0:
            if tag == "table":
                self._nest_depth -= 1
            return

        if tag in ("h2", "h3", "h4", "h5", "h6") and self._in_heading:
            self._section = _strip_html("".join(self._heading_parts))
            self._in_heading = False
            return

        if tag == "caption" and self._in_caption:
            if self._current is not None:
                self._current.caption = _strip_html("".join(self._caption_parts))
            self._in_caption = False
            return

        if tag in ("td", "th"):
            self._flush_cell()
            return

        if tag == "tr":
            self._flush_cell()
            self._flush_row()
            return

        if tag == "table":
            if self._skip:
                self._skip_depth -= 1
                if self._skip_depth <= 0:
                    self._skip = False
                    self._skip_depth = 0
                return
            if self._nest_depth > 0:
                # Closing a nested table — the outer table continues.
                self._nest_depth -= 1
                return
            self._flush_cell()

            self._flush_row()
            if self._stack:
                table = self._stack.pop()
                if table.rows:
                    self.tables.append(table)
            return

    def handle_data(self, data: str) -> None:
        if self._edit_depth or self._sub_depth:
            return
        if self._in_heading:
            self._heading_parts.append(data)
        elif self._in_caption:
            self._caption_parts.append(data)
        elif self._in_cell:
            self._cell_parts.append(data)


def parse_tables(html: str, *, include_navboxes: bool = False) -> list[Table]:
    """Parse all ``<table>`` elements from rendered wiki HTML.

    By default, navigation/notice boxes (``navbox``, ``messagebox``) and
    infobox layout tables are skipped — they're noise for content extraction.
    Pass ``include_navboxes=True`` to keep navbox/messagebox tables too.
    """
    parser = _TableParser(include_navboxes=include_navboxes)
    parser.feed(html)
    parser.close()
    return parser.tables


_RE_REF_LI = re.compile(
    r'<li\s+id="cite(?:&#95;|_)?note-([^"]+)"\s*>(.*?)</li>',
    re.DOTALL | re.IGNORECASE,
)
_RE_BACKLINK = re.compile(
    r'<span\s+class="mw-cite-backlink">.*?</span>',
    re.DOTALL | re.IGNORECASE,
)
_RE_REF_TEXT = re.compile(
    r'<span\s+class="reference-text">(.*)</span>\s*$',
    re.DOTALL | re.IGNORECASE,
)
_RE_BRACKET_REF = re.compile(r"\[(\d+)\]")


def parse_references(html: str) -> dict[str, str]:
    """Parse the ``<ol class=\"references\">`` footnote list into ``{ref_id: text}``.

    Keys are the reference identifier (e.g. ``"1"``, ``"dagger_2"``),
    matching the suffix of ``cite_note-<id>`` — the same ids captured in
    :attr:`Cell.ref_ids`. Values are the plain-text citation content
    (author, title, date, source URL text).
    """
    refs: dict[str, str] = {}
    for m in _RE_REF_LI.finditer(html):
        ref_id = _decode_id(m.group(1))
        inner = m.group(2)
        # Strip the backlink anchor block (the "^" link).
        inner = _RE_BACKLINK.sub("", inner, count=1)
        # Prefer the reference-text span content when present.
        rtm = _RE_REF_TEXT.search(inner)
        if rtm:
            inner = rtm.group(1)
        text = _strip_html(inner)
        if text:
            refs[ref_id] = text
    return refs


def _decode_id(raw: str) -> str:
    """Decode MediaWiki's HTML-entity-encoded ``&#95;`` (underscore) in ids."""
    return raw.replace("&#95;", "_")


def resolve_citations(text: str, references: dict[str, str]) -> list[str]:
    """Find ``[N]`` markers in ``text`` and return their resolved citations.

    Legacy helper — prefer structured :attr:`Cell.ref_ids` where available
    (it also resolves *named* markers like ``[d 1]``, which this regex
    cannot). Returns a list of citation strings (deduplicated, in order).
    """
    out: list[str] = []
    seen: set[str] = set()
    for m in _RE_BRACKET_REF.finditer(text):
        key = m.group(1)
        cite = references.get(key)
        if cite and cite not in seen:
            seen.add(cite)
            out.append(cite)
    return out


def resolve_ref_ids(ref_ids: list[str], references: dict[str, str]) -> list[str]:
    """Resolve structured citation ids to citation text (deduplicated)."""
    out: list[str] = []
    seen: set[str] = set()
    for rid in ref_ids:
        cite = references.get(rid)
        if cite and cite not in seen:
            seen.add(cite)
            out.append(cite)
    return out


def filter_tables(
    tables: list[Table],
    *,
    section: str | None = None,
    caption: str | None = None,
    css_class: str | None = None,
    drop_tables_only: bool = False,
) -> list[Table]:
    """Filter tables by section/caption/css_class (case-insensitive)."""
    out = list(tables)
    if drop_tables_only:
        out = [t for t in out if t.is_drop_table]
    if section is not None:
        sl = section.lower().strip()
        out = [t for t in out if t.section and t.section.lower() == sl]
    if caption is not None:
        cl = caption.lower()
        out = [t for t in out if t.caption and cl in t.caption.lower()]
    if css_class is not None:
        csl = css_class.lower()
        out = [t for t in out if t.css_class and csl in t.css_class.lower()]
    return out
