"""Command-line interface for the OSRS wiki client.

Usage::

    python -m osrswiki <command> [args]

Commands:
    search <query>            Search the wiki
    resolve <query>           Resolve an approximate name to a canonical title
    info <title>              Show a page overview (sections, tables, infoboxes)
    sections <title>          List sections (indented by level)
    extract <title>           Plain-text extract (intro by default)
    extract <title> -s SEC     Extract a specific section
    extract <title> --full    Full page text
    intro <title>             Intro section only (plain text)
    tables <title>            List all tables (--list) or print them
    drops <title> [-s SEC]    Monster drop table entries (bucket-backed)
    drops <title> --list      Compact drop overview (name, quantity, rarity)
    drop-sources <title>      Everywhere an item drops (incl. RDT; --no-rdt)
    infobox <title> [tmpl]    Parse an infobox template (default: Infobox Item)
    infoboxes <title>         Auto-detect and parse ALL infobox templates
    monster <title>           Parse Infobox Monster (wikitext)
    monster-data <title>      Typed monster stats (bucket)
    item <title>              Parse Infobox Item (wikitext)
    item-data <title>         Typed item data incl. high alch (bucket)
    bonuses <title>           Parse Infobox Bonuses
    quest <title>             Parse quest requirements + rewards
    subpages <title>          List subpages
    category <name>           List pages in a category
    backlinks <title>         Pages linking to a title
    embeddedin <template>     Pages transcluding a template
    bucket <lua query>        Raw Bucket query (must end in .run())
    html <title> [-s SEC]     Dump rendered HTML
    wikitext <title> [-s SEC] Dump raw wikitext

All output is JSON or markdown, designed for LLM consumption.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .wiki import Wiki, WikiError


def _dump_json(obj: Any) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def _print_table(t, fmt: str = "markdown") -> None:
    if t.caption:
        print(f"**Caption:** {t.caption}")
    if t.section:
        print(f"**Section:** {t.section}")
    print()
    print(t.to_str(fmt=fmt))
    print()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="osrswiki",
        description="LLM-friendly OSRS wiki client.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    def add_section_arg(sp):
        sp.add_argument("-s", "--section", help="section name or index", default=None)

    sp = sub.add_parser("search", help="search the wiki")
    sp.add_argument("query")
    sp.add_argument("-l", "--limit", type=int, default=10)

    sp = sub.add_parser("resolve", help="resolve to canonical title")
    sp.add_argument("query")

    sp = sub.add_parser("info", help="page overview")
    sp.add_argument("title")

    sp = sub.add_parser("sections", help="list sections")
    sp.add_argument("title")

    sp = sub.add_parser("extract", help="plain-text extract")
    sp.add_argument("title")
    add_section_arg(sp)
    sp.add_argument("--full", action="store_true", help="full page text")

    sp = sub.add_parser("intro", help="intro section only (plain text)")
    sp.add_argument("title")

    sp = sub.add_parser("tables", help="list or print tables")
    sp.add_argument("title")
    add_section_arg(sp)
    sp.add_argument("--caption", default=None)
    sp.add_argument("--css-class", dest="css_class", default=None)
    sp.add_argument("--include-navboxes", action="store_true", help="keep navbox/messagebox tables")
    sp.add_argument("--list", action="store_true", help="list tables only")
    sp.add_argument("--json", action="store_true", help="output as JSON dicts")
    sp.add_argument("--limit", type=int, default=None, help="max rows per table")

    sp = sub.add_parser("drops", help="monster drop table entries")
    sp.add_argument("title")
    add_section_arg(sp)
    sp.add_argument("--version", default=None, help="filter to one monster version")
    sp.add_argument("--list", action="store_true", help="compact overview (name, quantity, rarity)")

    sp = sub.add_parser("drop-sources", help="everywhere an item drops from")
    sp.add_argument("title")
    sp.add_argument("--no-rdt", dest="rdt", action="store_false",
                    help="exclude Rare/Gem Drop Table sources")

    sp = sub.add_parser("infobox", help="parse a specific infobox template")
    sp.add_argument("title")
    sp.add_argument("template", nargs="?", default="Infobox Item")

    sp = sub.add_parser("infoboxes", help="auto-detect and parse ALL infobox templates")
    sp.add_argument("title")

    sp = sub.add_parser("monster", help="parse Infobox Monster (wikitext)")
    sp.add_argument("title")

    sp = sub.add_parser("monster-data", help="typed monster stats (bucket)")
    sp.add_argument("title")

    sp = sub.add_parser("item", help="parse Infobox Item (wikitext)")
    sp.add_argument("title")

    sp = sub.add_parser("item-data", help="typed item data (bucket)")
    sp.add_argument("title")

    sp = sub.add_parser("bonuses", help="parse Infobox Bonuses")
    sp.add_argument("title")

    sp = sub.add_parser("quest", help="parse quest requirements + rewards")
    sp.add_argument("title")

    sp = sub.add_parser("subpages", help="list subpages")
    sp.add_argument("title")

    sp = sub.add_parser("category", help="list pages in a category")
    sp.add_argument("category")
    sp.add_argument("-l", "--limit", type=int, default=100)

    sp = sub.add_parser("backlinks", help="pages linking to a title")
    sp.add_argument("title")
    sp.add_argument("-l", "--limit", type=int, default=100)

    sp = sub.add_parser("embeddedin", help="pages transcluding a template")
    sp.add_argument("template")
    sp.add_argument("-l", "--limit", type=int, default=100)

    sp = sub.add_parser("bucket", help="raw Bucket Lua query (must end in .run())")
    sp.add_argument("query")

    sp = sub.add_parser("html", help="dump rendered HTML")
    sp.add_argument("title")
    add_section_arg(sp)
    sp.add_argument("--max", type=int, default=None, help="max chars to print")

    sp = sub.add_parser("wikitext", help="dump raw wikitext")
    sp.add_argument("title")
    add_section_arg(sp)
    sp.add_argument("--max", type=int, default=None, help="max chars to print")

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    wiki = Wiki()

    try:
        if args.command == "search":
            for r in wiki.search(args.query, limit=args.limit):
                print(f"{r['title']}  (pageid={r['pageid']}, words={r['wordcount']})")
                if r["snippet"]:
                    print(f"  {r['snippet']}")
            return 0

        if args.command == "resolve":
            print(wiki.resolve(args.query))
            return 0

        if args.command == "info":
            print(wiki.page_info(args.title))
            return 0

        if args.command == "sections":
            for s in wiki.sections(args.title):
                indent = "  " * max(0, s.level - 2)
                meta = f"  ({s.table_count} table(s))" if s.table_count else ""
                print(f"{indent}[{s.index}] {s.name}{meta}")
            return 0

        if args.command == "extract":
            if args.full and not args.section:
                print(wiki.extract(args.title))
            elif args.section:
                print(wiki.extract(args.title, section=args.section))
            else:
                print(wiki.intro(args.title))
            return 0

        if args.command == "intro":
            print(wiki.intro(args.title))
            return 0

        if args.command == "tables":
            tables = wiki.tables(
                args.title,
                section=args.section,
                caption=args.caption,
                css_class=args.css_class,
                include_navboxes=args.include_navboxes,
            )
            if args.list:
                for i, t in enumerate(tables):
                    meta = []
                    if t.section:
                        meta.append(f"section={t.section!r}")
                    if t.caption:
                        meta.append(f"caption={t.caption!r}")
                    if t.css_class:
                        meta.append(f"class={t.css_class!r}")
                    meta.append(f"{len(t.rows)} rows")
                    if t.is_drop_table:
                        meta.append("drop-table")
                    print(f"[{i}] {', '.join(meta)}")
                return 0
            if args.json:
                out = []
                for t in tables:
                    d = {
                        "caption": t.caption,
                        "section": t.section,
                        "css_class": t.css_class,
                        "is_drop_table": t.is_drop_table,
                        "headers": t.headers,
                        "rows": t.to_dicts(),
                    }
                    out.append(d)
                _dump_json(out)
                return 0
            for i, t in enumerate(tables):
                if args.limit:
                    short = t.__class__(rows=t.rows[: args.limit], caption=t.caption,
                                       section=t.section, css_class=t.css_class,
                                       is_drop_table=t.is_drop_table)
                    _print_table(short)
                    if len(t.rows) > args.limit:
                        print(f"  ... ({len(t.rows)} rows total, showing {args.limit})\n")
                else:
                    print(f"=== Table {i} ===")
                    _print_table(t)
            return 0

        if args.command == "drops":
            drops = wiki.drops(args.title, section=args.section, version=args.version)
            if args.list:
                for d in drops:
                    qty = d.get("quantity", "")
                    rar = d.get("rarity", "")
                    ver = f" [{d['version']}]" if d.get("version") else ""
                    print(f"{d['name']:30}  {qty:16}  {rar}{ver}")
            else:
                _dump_json(drops)
            return 0

        if args.command == "drop-sources":
            _dump_json(wiki.drop_sources(args.title, include_rdt=args.rdt))
            return 0

        if args.command == "infobox":
            _dump_json(wiki.infobox(args.title, args.template))
            return 0

        if args.command == "infoboxes":
            _dump_json(wiki.infoboxes(args.title))
            return 0

        if args.command == "monster":
            _dump_json(wiki.monster(args.title))
            return 0

        if args.command == "monster-data":
            _dump_json(wiki.monster_data(args.title))
            return 0

        if args.command == "item":
            _dump_json(wiki.item(args.title))
            return 0

        if args.command == "item-data":
            _dump_json(wiki.item_data(args.title))
            return 0

        if args.command == "bonuses":
            _dump_json(wiki.bonuses(args.title))
            return 0

        if args.command == "quest":
            _dump_json(wiki.quest(args.title))
            return 0

        if args.command == "subpages":
            for s in wiki.subpages(args.title):
                print(s)
            return 0

        if args.command == "category":
            for t in wiki.category_members(args.category, limit=args.limit):
                print(t)
            return 0

        if args.command == "backlinks":
            for t in wiki.backlinks(args.title, limit=args.limit):
                print(t)
            return 0

        if args.command == "embeddedin":
            for t in wiki.embedded_in(args.template, limit=args.limit):
                print(t)
            return 0

        if args.command == "bucket":
            _dump_json(wiki.bucket_run(args.query))
            return 0

        if args.command == "html":
            text = wiki.html(args.title, section=args.section)
            if args.max:
                text = text[: args.max]
            print(text)
            return 0

        if args.command == "wikitext":
            text = wiki.wikitext(args.title, section=args.section)
            if args.max:
                text = text[: args.max]
            print(text)
            return 0

    except WikiError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
