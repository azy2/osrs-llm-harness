"""Wikitext template parsing utilities.

Handles MediaWiki template invocation syntax ``{{Name|k=v|k2=v2}}``
with proper brace nesting, so templates containing other templates
(nested ``{{...}}``, ``[[...]]`` links, tables) parse correctly.
"""

from __future__ import annotations

import re
from typing import Iterator

# ═══════════════════════════════════════════════════════════════════
# Brace-aware scanning
# ═══════════════════════════════════════════════════════════════════


def find_template(text: str, name: str, start: int = 0) -> tuple[int, int] | None:
    """Find the span (start, end) of a ``{{Name ...}}`` template by name.

    Matches the template name at a word boundary so ``Infobox Item`` does
    not match ``Infobox Item bonus``. Handles nested templates.
    """
    pattern = re.compile(r"\{\{\s*" + re.escape(name) + r"\s*(?=[|}])", re.IGNORECASE)
    m = pattern.search(text, start)
    if not m:
        return None
    open_pos = m.start()
    depth = 0
    i = open_pos
    n = len(text)
    while i < n:
        if text[i : i + 2] == "{{":
            depth += 1
            i += 2
        elif text[i : i + 2] == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return (open_pos, i)
        elif text[i : i + 2] == "[[":
            # Skip over wiki links so ]] inside them doesn't confuse us.
            j = text.find("]]", i + 2)
            i = j + 2 if j != -1 else i + 2
        else:
            i += 1
    return None


def iter_templates(text: str) -> Iterator[tuple[str, str, int, int]]:
    """Yield ``(name, body, start, end)`` for every top-level template.

    ``body`` is the inner text (between ``{{Name`` and ``}}``), excluding
    the braces themselves but including the leading name.
    """
    i = 0
    n = len(text)
    while i < n:
        if text[i : i + 2] == "{{":
            start = i
            depth = 0
            j = i
            while j < n:
                if text[j : j + 2] == "{{":
                    depth += 1
                    j += 2
                elif text[j : j + 2] == "}}":
                    depth -= 1
                    j += 2
                    if depth == 0:
                        break
                elif text[j : j + 2] == "[[":
                    k = text.find("]]", j + 2)
                    j = k + 2 if k != -1 else j + 2
                else:
                    j += 1
            if depth != 0:
                return
            inner = text[start + 2 : j - 2]
            name = _template_name(inner)
            yield (name, inner, start, j)
            i = j
        else:
            i += 1


def _template_name(inner: str) -> str:
    """Extract the template name from the inner text of a template."""
    # Name ends at the first | or the first newline (whichever comes first),
    # but only at depth 0 within the inner text.
    depth_b = 0
    depth_l = 0
    for i, ch in enumerate(inner):
        if ch == "{":
            depth_b += 1
        elif ch == "}":
            depth_b -= 1
        elif ch == "[":
            depth_l += 1
        elif ch == "]":
            depth_l -= 1
        elif depth_b == 0 and depth_l == 0 and (ch == "|" or ch == "\n"):
            return inner[:i].strip()
    return inner.strip()


def split_template_params(body: str) -> list[tuple[str | None, str]]:
    """Split a template body into ``(key, value)`` pairs.

    The body is the text between ``{{Name`` and ``}}`` (including the
    name). Unnamed (positional) parameters get ``key=None``.

    Splits on ``|`` only at brace/link depth 0, so nested templates and
    links are preserved within values.
    """
    # Drop the leading name token (up to the first | or newline at depth 0).
    depth_b = 0
    depth_l = 0
    cut = len(body)
    for i, ch in enumerate(body):
        if ch == "{":
            depth_b += 1
        elif ch == "}":
            depth_b -= 1
        elif ch == "[":
            depth_l += 1
        elif ch == "]":
            depth_l -= 1
        elif depth_b == 0 and depth_l == 0 and (ch == "|" or ch == "\n"):
            cut = i
            break
    params_text = body[cut:]
    params_text = params_text.lstrip()
    if params_text.startswith("|"):
        params_text = params_text[1:]

    parts: list[str] = []
    depth_b = 0
    depth_l = 0
    current = []
    for ch in params_text:
        if ch == "{":
            depth_b += 1
            current.append(ch)
        elif ch == "}":
            depth_b -= 1
            current.append(ch)
        elif ch == "[":
            depth_l += 1
            current.append(ch)
        elif ch == "]":
            depth_l -= 1
            current.append(ch)
        elif ch == "|" and depth_b == 0 and depth_l == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    if current:
        parts.append("".join(current))

    result: list[tuple[str | None, str]] = []
    for part in parts:
        if "=" in part:
            # Split on the first = only.
            k, v = part.split("=", 1)
            key = k.strip()
            # A key must look like a parameter name, otherwise positional.
            if re.fullmatch(r"[A-Za-z0-9_ ]+", key):
                result.append((key, v.strip()))
                continue
        result.append((None, part.strip()))
    return result


def parse_template(text: str, name: str) -> dict[str, str] | None:
    """Parse a named template from wikitext into a ``{key: value}`` dict.

    Returns ``None`` if the template is not found. Values are raw
    (untrimmed of wikitext markup) — use :func:`clean_value` to normalize.
    """
    span = find_template(text, name)
    if span is None:
        return None
    start, end = span
    inner = text[start + 2 : end - 2]
    params = split_template_params(inner)
    result: dict[str, str] = {}
    for key, value in params:
        if key is not None:
            result[key] = value
    return result


# ═══════════════════════════════════════════════════════════════════
# Wikitext value cleaning
# ═══════════════════════════════════════════════════════════════════

_RE_FILE_EMBED = re.compile(r"\[\[(?:File|Image):[^\]]*\]\]", re.IGNORECASE)
_RE_NAMED_LINK = re.compile(r"\[\[([^|\]]+)\|([^\]]+)\]\]")
_RE_PLAIN_LINK = re.compile(r"\[\[([^\]]+)\]\]")
_RE_REF = re.compile(r"<ref[^>]*>.*?</ref>", re.DOTALL | re.IGNORECASE)
_RE_SELF_REF = re.compile(r"<ref[^>]*/>", re.IGNORECASE)
_RE_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_RE_BOLD_ITALIC = re.compile(r"'{2,}")
_RE_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_RE_SUP = re.compile(r"<sup>.*?</sup>", re.DOTALL | re.IGNORECASE)
_RE_SUB = re.compile(r"<sub>.*?</sub>", re.DOTALL | re.IGNORECASE)
_RE_TAG = re.compile(r"<[^>]+>")
_RE_ENTITY = re.compile(r"&[a-zA-Z0-9#]+;")
_RE_WS = re.compile(r"\s+")


def clean_value(val: str) -> str:
    """Strip wiki markup from a template/parameter value, returning plain text.

    Resolves common inline templates (``{{plink}}``, ``{{Coins}}``,
    ``{{SCP}}``) to their display text, removes links, refs, comments,
    and HTML tags, then collapses whitespace.
    """
    if not val:
        return ""
    val = _resolve_inline_templates(val)
    val = _RE_FILE_EMBED.sub("", val)
    val = _RE_NAMED_LINK.sub(r"\2", val)
    val = _RE_PLAIN_LINK.sub(r"\1", val)
    val = _RE_COMMENT.sub("", val)
    val = _RE_REF.sub("", val)
    val = _RE_SELF_REF.sub("", val)
    val = _RE_BR.sub(" ", val)
    val = _RE_SUP.sub("", val)
    val = _RE_SUB.sub("", val)
    val = _RE_BOLD_ITALIC.sub("", val)
    # Strip any remaining (unresolved) template braces.
    val = _strip_templates(val)
    val = _RE_TAG.sub("", val)
    val = _RE_ENTITY.sub(" ", val)
    val = _RE_WS.sub(" ", val)
    return val.strip()


def _strip_templates(text: str) -> str:
    """Remove residual ``{{...}}`` template invocations (nested-aware)."""
    out: list[str] = []
    depth = 0
    i = 0
    while i < len(text):
        if text[i : i + 2] == "{{":
            depth += 1
            i += 2
        elif depth > 0 and text[i : i + 2] == "}}":
            depth -= 1
            i += 2
        elif depth == 0:
            out.append(text[i])
            i += 1
        else:
            i += 1
    return "".join(out)


def _resolve_inline_templates(text: str) -> str:
    """Resolve a handful of common inline templates to display text."""

    def _plink(m: re.Match) -> str:
        params = m.group(1)
        fields = _split_top_level(params, "|")
        if len(fields) >= 2:
            txt = fields[1]
            tm = re.search(r"txt\s*=\s*(.*)", txt)
            if tm:
                return tm.group(1).strip()
            return txt.strip()
        return fields[0].strip() if fields else ""

    text = re.sub(r"\{\{plinkt?\s*\|([^}]*)\}\}", _plink, text, flags=re.IGNORECASE)
    text = re.sub(r"\{\{GEP\s*\|[^}]*\}\}", "", text, flags=re.IGNORECASE)

    def _coins(m: re.Match) -> str:
        return f"{m.group(1).strip()} coins"

    text = re.sub(r"\{\{Coins\s*\|([^}]*)\}\}", _coins, text, flags=re.IGNORECASE)
    text = re.sub(
        r"\{\{(?:NoCoins|Yesno|cl?)[^}]*\}\}", "", text, flags=re.IGNORECASE
    )

    def _scp(m: re.Match) -> str:
        fields = _split_top_level(m.group(1), "|")
        if len(fields) >= 2:
            return f"{fields[1]} {fields[0]}"
        return fields[0] if fields else ""

    text = re.sub(r"\{\{SCP\s*\|([^}]*)\}\}", _scp, text, flags=re.IGNORECASE)
    # Drop parser-function / variable templates entirely.
    text = re.sub(
        r"\{\{#(?:expr|var|vardefineecho|if|ifeq|ifexist|switch)[^}]*\}\}",
        "",
        text,
    )
    return text


def _split_top_level(text: str, sep: str) -> list[str]:
    """Split ``text`` on ``sep`` only at brace/link depth 0."""
    parts: list[str] = []
    current: list[str] = []
    depth_b = 0
    depth_l = 0
    i = 0
    while i < len(text):
        if text[i : i + 2] == "{{":
            depth_b += 1
            current.append(text[i : i + 2])
            i += 2
        elif text[i : i + 2] == "}}":
            depth_b -= 1
            current.append(text[i : i + 2])
            i += 2
        elif text[i : i + 2] == "[[":
            depth_l += 1
            current.append(text[i : i + 2])
            i += 2
        elif text[i : i + 2] == "]]":
            depth_l -= 1
            current.append(text[i : i + 2])
            i += 2
        elif text[i] == sep and depth_b == 0 and depth_l == 0:
            parts.append("".join(current))
            current = []
            i += 1
        else:
            current.append(text[i])
            i += 1
    if current:
        parts.append("".join(current))
    return parts
