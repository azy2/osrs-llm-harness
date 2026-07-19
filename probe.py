#!/usr/bin/env python3
"""Probe a wiki page with every osrswiki API method and report results.

Usage:
    python probe.py "Page Title"

Designed to surface edge cases: prints a per-method status (OK/EMPTY/ERROR)
and the shape of the returned data. Catches exceptions so one failing method
doesn't abort the probe.
"""
import sys, json, traceback
from osrswiki import Wiki

wiki = Wiki()

def status(label, ok, detail="", data=None):
    tag = "OK    " if ok else "EMPTY " if ok is None else "ERROR "
    print(f"  [{tag}] {label:20s} {detail}")
    if data is not None:
        s = json.dumps(data, ensure_ascii=False, default=str)
        if len(s) > 400:
            s = s[:400] + "..."
        print(f"           -> {s}")
    if not ok and ok is not None:
        # already printed exception in caller
        pass

def probe(title):
    print(f"\n{'='*70}\n{title}\n{'='*70}")
    # resolve already have title; just use it.
    # 1. page_info (discovery)
    try:
        info = wiki.page_info(title)
        print(f"\n--- page_info ---")
        print(info)
        print(f"  sections: {[s.name for s in info.sections][:20]}")
        print(f"  tables: {info.table_count}, infoboxes: {info.infobox_templates}")
    except Exception as e:
        print(f"\n--- page_info ---  ERROR: {e}")
        traceback.print_exc(limit=1)
        info = None

    # 2. intro
    try:
        intro = wiki.intro(title)
        print(f"\n--- intro --- ({len(intro)} chars)")
        print(intro[:300])
    except Exception as e:
        print(f"\n--- intro ---  ERROR: {e}")

    # 3. sections
    try:
        secs = wiki.sections(title)
        print(f"\n--- sections --- ({len(secs)})")
        for s in secs[:15]:
            print(f"  [{s.index}] L{s.level} {s.name}")
    except Exception as e:
        print(f"\n--- sections ---  ERROR: {e}")
        secs = []

    # 4. extract full
    try:
        full = wiki.extract(title)
        print(f"\n--- extract (full) --- ({len(full)} chars)")
        print(full[:300])
    except Exception as e:
        print(f"\n--- extract (full) ---  ERROR: {e}")

    # 5. tables
    try:
        tables = wiki.tables(title)
        print(f"\n--- tables --- ({len(tables)})")
        for i, t in enumerate(tables[:8]):
            cap = f"cap={t.caption!r}" if t.caption else ""
            sec = f"sec={t.section!r}" if t.section else ""
            cls = f"class={t.css_class!r}" if t.css_class else ""
            drop = " DROP" if t.is_drop_table else ""
            print(f"  [{i}] {len(t.rows)} rows {sec} {cap} {cls}{drop}")
            if t.headers:
                print(f"        headers: {t.headers}")
                if t.data_rows:
                    print(f"        row0:   {[c.text for c in t.data_rows[0]][:6]}")
    except Exception as e:
        print(f"\n--- tables ---  ERROR: {e}")
        tables = []

    # 6. infobox (try several common templates)
    for tmpl in ["Infobox Item", "Infobox Monster", "Infobox Bonuses", "Infobox Quest",
                 "Infobox Activity", "Infobox Minigame", "Infobox Pet", "Infobox NPC",
                 "Infobox Construction"]:
        try:
            result = wiki.infobox(title, tmpl)
            if result is not None:
                print(f"\n--- infobox {tmpl} --- ({len(result)} keys)")
                for k, v in list(result.items())[:12]:
                    sv = str(v)
                    if len(sv) > 80:
                        sv = sv[:80] + "..."
                    print(f"  {k}: {sv}")
        except Exception as e:
            print(f"\n--- infobox {tmpl} ---  ERROR: {e}")

    # 7. quest
    try:
        q = wiki.quest(title)
        if q is not None:
            print(f"\n--- quest ---")
            print(f"  difficulty={q['difficulty']} length={q['length']} qp={q['quest_points']}")
            print(f"  reqs: {len(q['requirements'])}, items: {len(q['items_required'])}, rewards: {len(q['rewards'])}")
            for r in q["requirements"][:8]:
                print(f"    {r}")
            for r in q["rewards"][:8]:
                print(f"    {r}")
    except Exception as e:
        print(f"\n--- quest ---  ERROR: {e}")

    # 8. monster
    try:
        m = wiki.monster(title)
        if m is not None:
            print(f"\n--- monster --- ({len(m)} keys, versions={len(m.get('versions', []))})")
            for k in ["name","combat","hitpoints","slaylvl","att","str","def"]:
                if k in m:
                    print(f"  {k}: {m[k]}")
    except Exception as e:
        print(f"\n--- monster ---  ERROR: {e}")

    # 9. item
    try:
        it = wiki.item(title)
        if it is not None:
            print(f"\n--- item --- ({len(it)} keys)")
            for k in ["name","members","equipable","value","id","examine"]:
                if k in it:
                    print(f"  {k}: {it[k]}")
    except Exception as e:
        print(f"\n--- item ---  ERROR: {e}")

    # 10. drops
    try:
        drops = wiki.drops(title)
        print(f"\n--- drops (whole page) --- ({len(drops)})")
        for d in drops[:5]:
            print(f"  {d.get('name','?')}: {d.get('rarity','?')} x{d.get('quantity','?')}")
    except Exception as e:
        print(f"\n--- drops ---  ERROR: {e}")

    # 11. drop_sources
    try:
        srcs = wiki.drop_sources(title)
        print(f"\n--- drop_sources --- ({len(srcs)})")
        for s in srcs[:5]:
            print(f"  {s.get('source','?')}: {s.get('rarity','?')}")
    except Exception as e:
        print(f"\n--- drop_sources ---  ERROR: {e}")

    # 12. subpages
    try:
        subs = wiki.subpages(title)
        print(f"\n--- subpages --- ({len(subs)})")
        for s in subs[:10]:
            print(f"  {s}")
    except Exception as e:
        print(f"\n--- subpages ---  ERROR: {e}")

    # 13. wikitext (raw)
    try:
        wt = wiki.wikitext(title)
        print(f"\n--- wikitext --- ({len(wt)} chars)")
        print(wt[:300])
    except Exception as e:
        print(f"\n--- wikitext ---  ERROR: {e}")

    # 14. html (rendered)
    try:
        html = wiki.html(title)
        print(f"\n--- html --- ({len(html)} chars)")
    except Exception as e:
        print(f"\n--- html ---  ERROR: {e}")

if __name__ == "__main__":
    title = sys.argv[1] if len(sys.argv) > 1 else "Dragon scimitar"
    probe(title)
