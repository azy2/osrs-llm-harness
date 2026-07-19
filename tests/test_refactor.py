"""Tests for the v2 refactor: bucket client, parser fixes, redirect/error
handling, provenance, and new discovery surfaces.

Unit tests use synthetic HTML/JSON; integration tests hit the live wiki
(cached after first run).
"""

import json
import time

import pytest

from osrswiki import (
    ApiError,
    PageNotFound,
    Wiki,
    WikiError,
    parse_rarity,
    parse_tables,
)
from osrswiki.bucket import BUCKET_SCHEMAS, Or, schema
from osrswiki.client import DEFAULT_CACHE_TTL, ApiClient
from osrswiki.extractors import (
    drop_entry_from_bucket_row,
    extract_drops_from_table,
)
from osrswiki.tables import parse_references, resolve_ref_ids


# ═══════════════════════════════════════════════════════════════════
# Cache TTL & error handling (client)
# ═══════════════════════════════════════════════════════════════════


class TestClient:
    def test_default_ttl_is_one_hour(self):
        assert DEFAULT_CACHE_TTL == 3600

    def test_api_error_raises_not_cached(self, tmp_path):
        api = ApiClient(cache_dir=tmp_path)
        with pytest.raises(ApiError) as exc:
            api.get({"action": "parse", "page": "Zzx definitely not a page qzx"})
        assert exc.value.code == "missingtitle"
        # The error must not have been written to the cache.
        assert list(tmp_path.glob("api_*.json")) == []

    def test_bucket_error_raises(self, tmp_path):
        api = ApiClient(cache_dir=tmp_path)
        with pytest.raises(ApiError) as exc:
            api.get({"action": "bucket", "query": "bucket('no_such_bucket').select('x').run()"})
        assert "does not exist" in str(exc.value)
        assert list(tmp_path.glob("api_*.json")) == []

    def test_cached_error_still_raises_on_reread(self, tmp_path):
        # A poisoned cache file written by an old client version must
        # still raise rather than return the error body as data.
        api = ApiClient(cache_dir=tmp_path)
        key = api._cache_key({"action": "parse", "page": "X"})
        (tmp_path / f"api_{key}.json").write_text(
            json.dumps({"error": {"code": "missingtitle", "info": "nope"}})
        )
        # mtime is fresh, so this is a cache "hit" — must raise.
        with pytest.raises(ApiError):
            api.get({"action": "parse", "page": "X"})


# ═══════════════════════════════════════════════════════════════════
# Nested tables & <sub> suppression (parser)
# ═══════════════════════════════════════════════════════════════════


class TestNestedTables:
    def test_nested_table_does_not_corrupt_outer(self):
        html = """
        <table class="wikitable"><caption>Outer</caption>
        <tr><th>Name</th><th>Details</th></tr>
        <tr><td>Row1</td><td><table class="wikitable"><tr><td>inner a</td><td>inner b</td></tr></table></td></tr>
        <tr><td>Row2</td><td>plain</td></tr>
        <tr><td>Row3</td><td>more</td></tr>
        </table>
        """
        (t,) = parse_tables(html)
        # header + 3 data rows, all present; inner text flattened into cell
        assert len(t.rows) == 4
        assert t.rows[1][0].text == "Row1"
        assert "inner a" in t.rows[1][1].text
        assert t.rows[2][0].text == "Row2"
        assert t.rows[3][0].text == "Row3"

    def test_table_after_nested_table(self):
        html = """
        <table class="wikitable"><tr><td>x</td><td><table><tr><td>y</td></tr></table></td></tr></table>
        <table class="wikitable"><tr><th>A</th></tr><tr><td>1</td></tr></table>
        """
        ts = parse_tables(html)
        assert len(ts) == 2
        assert ts[1].headers == ["A"]

    def test_infobox_with_nested_table_still_skipped(self):
        html = """
        <table class="infobox"><tr><td><table><tr><td>inner</td></tr></table></td></tr>
        <tr><td>after nested</td></tr></table>
        <table class="wikitable"><tr><th>Real</th></tr><tr><td>1</td></tr></table>
        """
        ts = parse_tables(html)
        assert len(ts) == 1
        assert ts[0].headers == ["Real"]


class TestSubSuppression:
    def test_members_marker_not_in_cell_text(self):
        html = """
        <table class="wikitable item-drops">
        <tr><th>Item</th><th>Quantity</th><th>Rarity</th></tr>
        <tr><td><a href="/w/Iron_bolts">Iron bolts</a><sub title="Members-only">(m)</sub></td>
            <td>2–12</td>
            <td><span data-drop-fraction="10/128">10/128</span></td></tr>
        </table>
        """
        (t,) = parse_tables(html)
        entries = extract_drops_from_table(t)
        assert entries[0].name == "Iron bolts"
        assert "(m)" not in entries[0].name

    def test_sup_citation_marker_kept(self):
        html = """
        <table class="wikitable item-drops">
        <tr><th>Item</th><th>Rarity</th></tr>
        <tr><td>Whip</td>
            <td><span data-drop-fraction="1/512">1/512</span><sup id="cite_ref-1" class="reference"><a href="#cite_note-1">[1]</a></sup></td></tr>
        </table>
        """
        (t,) = parse_tables(html)
        assert "[1]" in t.rows[1][1].text


class TestCitationCapture:
    def test_named_ref_captured_via_href(self):
        """Named markers like [d 1] resolve via their cite_note href."""
        html = """
        <table class="wikitable item-drops">
        <tr><th>Item</th><th>Rarity</th></tr>
        <tr><td>Key (medium)</td>
            <td>Always<sup id="cite_ref-1" class="reference"><a href="#cite_note-1"><span class="cite-bracket">[</span>d 1<span class="cite-bracket">]</span></a></sup></td></tr>
        </table>
        <ol class="references">
        <li id="cite_note-1"><span class="mw-cite-backlink"><b><a href="#cite_ref-1">^</a></b></span> <span class="reference-text">Only in free-to-play.</span></li>
        </ol>
        """
        (t,) = parse_tables(html)
        refs = parse_references(html)
        entries = extract_drops_from_table(t, refs)
        assert entries[0].citations == ["Only in free-to-play."]

    def test_numeric_ref_via_href(self):
        html = """
        <table class="wikitable item-drops">
        <tr><th>Item</th><th>Rarity</th></tr>
        <tr><td>Whip</td>
            <td><span data-drop-fraction="1/512">1/512</span><sup id="cite_ref-2" class="reference"><a href="#cite_note-2">[2]</a></sup></td></tr>
        </table>
        <ol class="references">
        <li id="cite_note-2"><span class="mw-cite-backlink">^</span> <span class="reference-text">Jagex. Drop Rates.</span></li>
        </ol>
        """
        (t,) = parse_tables(html)
        refs = parse_references(html)
        entries = extract_drops_from_table(t, refs)
        assert entries[0].citations == ["Jagex. Drop Rates."]


class TestDuplicateHeaders:
    def test_to_dicts_dedupes_headers(self):
        html = """
        <table class="wikitable">
        <tr><th>Name</th><th>Price</th><th>Price</th></tr>
        <tr><td>x</td><td>1</td><td>2</td></tr>
        </table>
        """
        (t,) = parse_tables(html)
        (row,) = t.to_dicts()
        assert row == {"name": "x", "price": "1", "price_2": "2"}


# ═══════════════════════════════════════════════════════════════════
# Bucket query builder (unit)
# ═══════════════════════════════════════════════════════════════════


class TestBucketBuilder:
    def test_basic_query(self):
        from osrswiki.bucket import BucketClient
        c = BucketClient(ApiClient())
        q = (
            c.query("dropsline")
            .where("page_name", "Abyssal demon")
            .where("item_name", "Abyssal whip")
            .select("page_name", "drop_json")
            .limit(5)
        )
        assert q.to_lua() == (
            "bucket('dropsline').where({'page_name','Abyssal demon'})"
            ".where({'item_name','Abyssal whip'})"
            ".select('page_name','drop_json').limit(5)"
        )

    def test_quote_escaping(self):
        from osrswiki.bucket import BucketClient
        c = BucketClient(ApiClient())
        q = c.query("dropsline").where("item_name", "Zulrah's scales").select("item_name")
        assert "Zulrah\\'s scales" in q.to_lua()

    def test_boolean_value(self):
        from osrswiki.bucket import BucketClient
        c = BucketClient(ApiClient())
        q = c.query("dropsline").where("rare_drop_table", True).select("item_name")
        assert "{rare_drop_table,true}".replace("{", "{").replace("}", "}") in q.to_lua().replace("'", "")
        assert ",true}" in q.to_lua()

    def test_or_clause(self):
        from osrswiki.bucket import BucketClient
        c = BucketClient(ApiClient())
        q = (
            c.query("infobox_item")
            .where(Or(("page_name", "X"), ("page_name_sub", "X")))
            .select("item_name")
        )
        lua = q.to_lua()
        assert "bucket.Or({'page_name','X'},{'page_name_sub','X'})" in lua

    def test_operator_clause(self):
        from osrswiki.bucket import BucketClient
        c = BucketClient(ApiClient())
        q = c.query("infobox_monster").where("combat_level", ">", 100).select("name")
        assert "{'combat_level','>',100}" in q.to_lua()

    def test_select_validation_against_schema(self):
        from osrswiki.bucket import BucketClient
        c = BucketClient(ApiClient())
        with pytest.raises(ValueError) as exc:
            c.query("infobox_item").select("not_a_field")
        assert "not_a_field" in str(exc.value)
        assert "high_alchemy_value" in str(exc.value)  # suggests known fields

    def test_unknown_bucket_not_validated(self):
        from osrswiki.bucket import BucketClient
        c = BucketClient(ApiClient())
        # Unknown bucket: no local validation (API error would surface).
        q = c.query("some_other_bucket").select("whatever")
        assert "some_other_bucket" in q.to_lua()

    def test_schema_helper(self):
        assert schema("dropsline") is not None
        assert "drop_json" in schema("dropsline")
        assert schema("nonexistent") is None
        assert "high_alchemy_value" in BUCKET_SCHEMAS["infobox_item"]
        assert "slayer_experience" in BUCKET_SCHEMAS["infobox_monster"]


class TestBucketRowParsing:
    def _row(self, drop_json: dict, **kw) -> dict:
        row = {
            "page_name": kw.get("page_name", "Zulrah"),
            "page_name_sub": kw.get("page_name_sub", "Zulrah"),
            "item_name": drop_json.get("Dropped item", ""),
            "drop_json": json.dumps(drop_json),
        }
        if "rare_drop_table" in kw:
            row["rare_drop_table"] = kw["rare_drop_table"]
        return row

    def test_comma_rarity_multi_roll(self):
        row = self._row({
            "Dropped item": "Tanzanite fang", "Drop Quantity": "1",
            "Rarity": "1/1,024", "Rolls": 2, "Quantity Low": 1, "Quantity High": 1,
            "Drop Value": 66000, "Drop type": "combat", "Drop level": "725",
            "League region": "Tirannwn",
        })
        e = drop_entry_from_bucket_row(row)
        assert e.rarity == "2 × 1/1,024"
        assert e.rarity_fraction == "1/1024"
        assert e.rolls == 2
        assert e.per_roll_fraction == "1/1024"
        assert e.per_roll_percent == 0.0977
        assert e.high_alch == "66,000"
        assert e.drop_type == "combat"
        assert e.version is None  # page_name_sub == page_name

    def test_always_normalizes_to_1_over_1(self):
        row = self._row({
            "Dropped item": "Zulrah's scales", "Drop Quantity": "100–299",
            "Rarity": "Always", "Rolls": 1, "Quantity Low": 100, "Quantity High": 299,
            "Drop Value": 12, "Drop type": "combat",
        })
        e = drop_entry_from_bucket_row(row)
        assert e.rarity == "Always"
        assert e.rarity_fraction == "1/1"
        assert e.per_roll_percent == 100.0
        assert e.quantity_min == 100
        assert e.quantity_max == 299

    def test_version_from_page_name_sub(self):
        row = self._row(
            {
                "Dropped item": "Abyssal whip", "Drop Quantity": "1",
                "Rarity": "1/512", "Rolls": 1, "Quantity Low": 1, "Quantity High": 1,
                "Drop Value": 72000, "Drop type": "combat",
            },
            page_name="Abyssal demon",
            page_name_sub="Abyssal demon#Standard",
        )
        e = drop_entry_from_bucket_row(row)
        assert e.version == "Standard"

    def test_notes_cleaned(self):
        row = self._row({
            "Dropped item": "Coins", "Drop Quantity": "5",
            "Rarity": "18/128", "Rolls": 1, "Quantity Low": 5, "Quantity High": 5,
            "Drop Value": 1, "Drop type": "combat",
            "Name Notes": '<sub title="Free-to-play-only">(f)</sub>',
        })
        e = drop_entry_from_bucket_row(row)
        assert e.notes == "(f)"
        assert "<" not in (e.notes or "")


# ═══════════════════════════════════════════════════════════════════
# Integration (live, cached)
# ═══════════════════════════════════════════════════════════════════


wiki = Wiki()


class TestBucketDropsIntegration:
    def test_zulrah_fang_rate_not_corrupted(self):
        drops = wiki.drops("Zulrah")
        fang = [d for d in drops if d["name"] == "Tanzanite fang"][0]
        assert fang["rarity_fraction"] == "1/1024"
        assert fang["rolls"] == 2
        assert fang["per_roll_fraction"] == "1/1024"
        assert fang["per_roll_percent"] == 0.0977
        assert fang["high_alch"] == "66,000"

    def test_zulrah_expected_kills_downstream(self):
        import osrs_math as m

        drops = wiki.drops("Zulrah")
        assert m.expected_kills_for_item(drops, "Tanzanite fang") == 512.0
        assert m.kills_for_confidence(drops, "Tanzanite fang", 0.5) == 355

    def test_every_bucket_drop_has_alch_and_provenance(self):
        drops = wiki.drops("Abyssal demon")
        assert drops, "bucket returned no drops"
        for d in drops:
            assert d.get("high_alch"), f"missing high_alch for {d['name']}"
            assert d.get("drop_type"), f"missing drop_type for {d['name']}"
            assert d.get("league_region"), f"missing league_region for {d['name']}"

    def test_version_filter(self):
        all_drops = wiki.drops("Abyssal demon")
        wild = wiki.drops("Abyssal demon", version="Wilderness Slayer Cave")
        assert 0 < len(wild) < len(all_drops)
        assert all(d.get("version") == "Wilderness Slayer Cave" for d in wild)
        versions = {d.get("version") for d in all_drops}
        assert "Standard" in versions

    def test_guard_drop_type_distinguishes_pickpocket(self):
        drops = wiki.drops("Guard")
        types = {d.get("drop_type") for d in drops}
        assert "combat" in types
        assert "thieving" in types

    def test_members_marker_stripped(self):
        drops = wiki.drops("Guard")
        polluted = [d["name"] for d in drops if "(m)" in d["name"] or "(f)" in d["name"]]
        assert polluted == []

    def test_html_section_path_still_works(self):
        drops = wiki.drops("Abyssal demon", section="Weapons and armour", occurrence=1)
        names = [d["name"] for d in drops]
        assert "Abyssal whip" in names
        whip = [d for d in drops if d["name"] == "Abyssal whip"][0]
        assert whip["rarity_fraction"] == "1/512"
        # HTML path carries section provenance.
        assert whip.get("section") == "Weapons and armour"
        # ...and GE price (which the bucket path doesn't have).
        assert whip.get("price")


class TestDropSourcesIntegration:
    def test_abyssal_whip_sources(self):
        srcs = wiki.drop_sources("Abyssal whip")
        names = [s["source"] for s in srcs]
        assert "Abyssal demon" in names
        assert "Unsired" in names
        for s in srcs:
            assert s["rarity"], f"missing rarity for {s['source']}"
            assert "via_rare_drop_table" in s

    def test_bucket_covers_more_than_html_table(self):
        # The item page's {{Drop sources}} table shows a handful of direct
        # sources; the bucket knows every DropsLine on the wiki.
        srcs = wiki.drop_sources("Shield left half")
        assert len(srcs) > 10

    def test_include_rdt_toggle(self):
        all_srcs = wiki.drop_sources("Shield left half", include_rdt=True)
        direct = wiki.drop_sources("Shield left half", include_rdt=False)
        assert len(direct) <= len(all_srcs)
        assert all(not s.get("via_rare_drop_table") for s in direct)


class TestRedirectsAndErrors:
    def test_item_follows_redirect(self):
        item = wiki.item("D scim")
        assert item is not None
        assert item["name"] == "Dragon scimitar"

    def test_intro_follows_redirect(self):
        assert "dragon hunter lance" in wiki.intro("DHL").lower()

    def test_resolve_canonicalizes(self):
        assert wiki.resolve("dragon scimmy") == "Dragon scimitar"

    def test_missing_page_raises(self):
        with pytest.raises(PageNotFound):
            wiki.wikitext("Zzx not a page xzz")
        with pytest.raises(PageNotFound):
            wiki.intro("Zzx not a page xzz")
        with pytest.raises(PageNotFound):
            wiki.tables("Zzx not a page xzz")

    def test_bad_section_raises(self):
        with pytest.raises(WikiError):
            wiki.extract("Zulrah", section="No such section")

    def test_missing_item_infobox_returns_none(self):
        # Real page, wrong infobox type → None (not an error).
        assert wiki.item("Zulrah") is None


class TestExtractMarkers:
    def test_table_only_section_returns_marker(self):
        text = wiki.extract("Zulrah", section="Weapons and armour")
        assert "no prose" in text
        assert "table" in text.lower()

    def test_prose_section_unchanged(self):
        text = wiki.extract("Zulrah", section="Drops")
        assert "two rolls" in text


class TestPageInfoV2:
    def test_hierarchy_children(self):
        info = wiki.page_info("Zulrah")
        drops_sec = [s for s in info.sections if s.name == "Drops"][0]
        names = {s.index: s.name for s in info.sections}
        child_names = [names[i] for i in drops_sec.children]
        assert "Uniques" in child_names
        assert "Tertiary" in child_names

    def test_section_table_counts(self):
        info = wiki.page_info("Zulrah")
        uniques = [s for s in info.sections if s.name == "Uniques"][0]
        assert uniques.table_count >= 1

    def test_disambiguation_detected(self):
        info = wiki.page_info("DHL")
        assert info.is_disambiguation is False  # DHL redirects → real page
        info2 = wiki.page_info("Whip")
        assert isinstance(info2.is_disambiguation, bool)

    def test_str_shows_hierarchy(self):
        info = wiki.page_info("Zulrah")
        rendered = str(info)
        assert "children:" in rendered


class TestTypedData:
    def test_item_data(self):
        rows = wiki.item_data("Abyssal whip")
        assert rows
        row = rows[0]
        assert row["high_alchemy_value"] == 72000
        assert row["item_name"] == "Abyssal whip"
        assert row["weight"] == 0.453

    def test_monster_data_versions(self):
        rows = wiki.monster_data("Abyssal demon")
        assert len(rows) == 3
        subs = {r["page_name_sub"] for r in rows}
        assert "Abyssal demon#Standard" in subs
        for r in rows:
            assert r["combat_level"] == 124
            assert r["hitpoints"] == 150

    def test_item_data_empty_for_non_item(self):
        assert wiki.item_data("Zulrah") == []


class TestDiscovery:
    def test_category_members(self):
        members = wiki.category_members("Money making guides")
        assert any("Money making guide" in m for m in members)

    def test_backlinks(self):
        links = wiki.backlinks("Abyssal whip")
        assert len(links) > 0

    def test_embedded_in(self):
        pages = wiki.embedded_in("Infobox Monster")
        assert len(pages) > 0
        assert all(isinstance(p, str) for p in pages)


class TestQuestFixes:
    def test_rfd_cooks_assistant_is_quest(self):
        q = wiki.quest("Recipe for Disaster")
        quest_reqs = {r.get("name") for r in q["requirements"] if r["type"] == "quest"}
        assert "Cook's Assistant" in quest_reqs

    def test_no_header_leak_as_text_req(self):
        q = wiki.quest("Dragon Slayer II")
        texts = [r.get("text", "") for r in q["requirements"] if r["type"] == "text"]
        assert not any("Completion of the following" in t for t in texts)
