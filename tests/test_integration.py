"""Integration tests against the live OSRS wiki.

These hit the real wiki API the first time and cache results, so subsequent
runs are fast and offline. They validate that the parsers correctly handle
the quirks of real wiki pages.

Requires network on first run. Mark the whole module slow/integration.
"""

import pytest

from osrswiki import Wiki


# Module-scoped client shares the on-disk cache.
wiki = Wiki()


# ═══════════════════════════════════════════════════════════════════
# Section list & section contents
# ═══════════════════════════════════════════════════════════════════


class TestSections:
    def test_section_list(self):
        secs = wiki.sections("Dragon scimitar")
        names = [s.name for s in secs]
        assert "Combat stats" in names
        assert "Special attack" in names
        assert all(isinstance(s.index, int) for s in secs)
        assert all(s.index > 0 for s in secs)

    def test_section_extract(self):
        text = wiki.extract("Dragon scimitar", section="Special attack")
        assert "Sever" in text
        assert "55%" in text

    def test_intro_extract(self):
        intro = wiki.intro("Dragon scimitar")
        assert "dragon scimitar" in intro.lower()
        assert "Monkey Madness I" in intro

    def test_section_index_lookup(self):
        idx = wiki.section_index("Dragon scimitar", "combat stats")
        assert idx is not None
        assert isinstance(idx, int)


class TestDuplicateSections:
    """Pages with the same section name repeated (e.g. diary Rewards)."""

    def test_section_indices_lists_all_duplicates(self):
        # Every diary page has four "Rewards" sections (one per tier).
        idxs = wiki.section_indices("Karamja Diary", "Rewards")
        assert idxs == [3, 5, 7, 9]

    def test_ambiguous_name_warns_and_returns_first(self, recwarn):
        import warnings

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            text = wiki.extract("Karamja Diary", section="Rewards")
        # Still returns content (the first tier, Easy).
        assert "Karamja gloves 1" in text
        assert any("ambiguous" in str(w.message) for w in caught)

    def test_occurrence_selects_specific_duplicate(self):
        easy = wiki.extract("Karamja Diary", section="Rewards", occurrence=1)
        hard = wiki.extract("Karamja Diary", section="Rewards", occurrence=3)
        assert "Karamja gloves 1" in easy
        assert "Karamja gloves 3" in hard
        assert easy != hard

    def test_numeric_index_returns_correct_duplicate(self):
        # Previously the name-keyed split returned the first Rewards for *any*
        # index. Now numeric indices resolve to the right section body.
        idxs = wiki.section_indices("Karamja Diary", "Rewards")
        bodies = [wiki.extract("Karamja Diary", section=i) for i in idxs]
        gloves = [b for b in bodies if "Karamja gloves" in b]
        assert len(gloves) == 4
        # Each tier mentions a different glove number.
        assert "gloves 1" in bodies[0]
        assert "gloves 4" in bodies[3]


# ═══════════════════════════════════════════════════════════════════
# Quest requirements & rewards
# ═══════════════════════════════════════════════════════════════════


class TestQuest:
    def test_animal_magnetism(self):
        q = wiki.quest("Animal Magnetism")
        assert q is not None
        assert q["difficulty"] == "Intermediate"
        assert q["length"] == "Medium"
        assert q["quest_points"] == "1"

    def test_quest_requirements(self):
        q = wiki.quest("Animal Magnetism")
        skills = [r for r in q["requirements"] if r["type"] == "skill"]
        skill_map = {r["skill"]: r for r in skills}
        assert skill_map["Slayer"]["level"] == "18"
        assert skill_map["Slayer"]["boostable"] is False
        assert skill_map["Slayer"]["required_to_start"] is True
        assert skill_map["Woodcutting"]["level"] == "35"

    def test_quest_prerequisites(self):
        q = wiki.quest("Animal Magnetism")
        quests = {r["name"] for r in q["requirements"] if r["type"] == "quest"}
        assert {"The Restless Ghost", "Ernest the Chicken", "Priest in Peril"} <= quests

    def test_quest_xp_rewards(self):
        q = wiki.quest("Animal Magnetism")
        xp = {r["skill"]: r["xp"] for r in q["rewards"] if r["type"] == "xp"}
        assert xp["Crafting"] == "1,000"
        assert xp["Fletching"] == "1,000"
        assert xp["Slayer"] == "1,000"
        assert xp["Woodcutting"] == "2,500"

    def test_quest_item_reward(self):
        q = wiki.quest("Animal Magnetism")
        items = [r for r in q["rewards"] if r["type"] == "item"]
        assert any("Ava's attractor" in r["name"] for r in items)


# ═══════════════════════════════════════════════════════════════════
# Monster stats
# ═══════════════════════════════════════════════════════════════════


class TestMonster:
    def test_abyssal_demon(self):
        m = wiki.monster("Abyssal demon")
        assert m is not None
        assert m["name"] == "Abyssal demon"
        assert m["combat"] == "124"
        assert m["hitpoints"] == "150"
        assert m["slaylvl"] == "85"
        assert m["slayxp"] == "150"
        assert m["att"] == "97"
        assert m["def"] == "135"

    def test_abyssal_demon_versions(self):
        m = wiki.monster("Abyssal demon")
        assert "versions" in m
        versions = m["versions"]
        assert len(versions) == 3
        assert versions[0]["name"] == "Standard"
        assert versions[1]["name"] == "Catacombs of Kourend"
        assert versions[2]["name"] == "Wilderness Slayer Cave"


# ═══════════════════════════════════════════════════════════════════
# Item stats & bonuses
# ═══════════════════════════════════════════════════════════════════


class TestItem:
    def test_dragon_scimitar_item(self):
        item = wiki.item("Dragon scimitar")
        assert item is not None
        assert item["name"] == "Dragon scimitar"
        assert item["members"] == "Yes"
        assert item["equipable"] == "Yes"
        assert item["id"] == "4587"

    def test_dragon_scimitar_bonuses(self):
        b = wiki.bonuses("Dragon scimitar")
        assert b is not None
        assert b["slot"] == "weapon"
        assert b["aslash"] == "+67"
        assert b["str"] == "+66"
        assert b["speed"] == "4"


# ═══════════════════════════════════════════════════════════════════
# Drop tables
# ═══════════════════════════════════════════════════════════════════


class TestDrops:
    def test_abyssal_demon_weapons(self):
        drops = wiki.drops("Abyssal demon", section="Weapons and armour")
        assert len(drops) >= 7
        names = [d["name"] for d in drops]
        assert "Black sword" in names
        assert "Abyssal whip" in names
        whip = [d for d in drops if d["name"] == "Abyssal whip"][0]
        # The [1] citation marker is preserved in the rarity text.
        assert "1/512" in whip["rarity"]
        assert whip["rarity_fraction"] == "1/512"

    def test_drops_have_rarity_fraction(self):
        drops = wiki.drops("Abyssal demon", section="Weapons and armour")
        for d in drops:
            assert d["rarity_fraction"], f"missing rarity_fraction for {d['name']}"
            assert d["quantity"], f"missing quantity for {d['name']}"

    def test_drop_citations_resolved(self):
        drops = wiki.drops("Abyssal demon", section="Weapons and armour")
        # At least one drop in this section carries a [N] citation marker
        # (the abyssal whip and abyssal dagger rates are both cited).
        cited = [d for d in drops if d.get("citations")]
        assert len(cited) >= 1, "expected at least one cited drop rate"
        for d in cited:
            # Each citation is non-empty plain text referencing a source.
            for cite in d["citations"]:
                assert len(cite) > 10
        # The whip's 1/512 rate is cited — confirm the marker is preserved
        # in the rarity text and resolved to a citation.
        whip = [d for d in drops if d["name"] == "Abyssal whip"][0]
        assert "[" in whip["rarity"]  # marker preserved
        assert whip.get("citations"), "whip drop rate should be cited"

    def test_abyssal_demon_100_percent(self):
        drops = wiki.drops("Abyssal demon", section="100%")
        assert any(d["name"] == "Abyssal ashes" and d["rarity"] == "Always" for d in drops)


# ═══════════════════════════════════════════════════════════════════
# Drop sources (item → where it drops from)
# ═══════════════════════════════════════════════════════════════════


class TestDropSources:
    def test_shield_left_half(self):
        sources = wiki.drop_sources("Shield left half")
        assert len(sources) >= 3
        skotizo = [s for s in sources if s["source"] == "Skotizo"][0]
        assert skotizo["rarity"] == "1/100"
        assert skotizo["rarity_fraction"] == "1/100"
        assert skotizo["level"] == "321"

    def test_sources_have_rarity(self):
        sources = wiki.drop_sources("Shield left half")
        for s in sources:
            assert s["rarity"], f"missing rarity for {s['source']}"


# ═══════════════════════════════════════════════════════════════════
# Tables (general)
# ═══════════════════════════════════════════════════════════════════


class TestTables:
    def test_mahogany_homes_tables(self):
        tables = wiki.tables("Mahogany Homes")
        assert len(tables) >= 10
        # Experience costs section should have tables.
        exp_tables = [t for t in tables if t.section == "Experience costs"]
        assert len(exp_tables) >= 3

    def test_table_markdown(self):
        tables = wiki.tables("Mahogany Homes", section="Experience costs")
        md = tables[0].to_markdown()
        assert "|" in md
        assert "---" in md

    def test_table_to_dicts(self):
        tables = wiki.tables("Mahogany Homes")
        # Find a wikitable with headers.
        for t in tables:
            if t.headers and "wikitable" in (t.css_class or ""):
                d = t.to_dicts()
                assert isinstance(d, list)
                assert isinstance(d[0], dict)
                return
        pytest.skip("no suitable table found")

    def test_table_filter_by_css_class(self):
        from osrswiki import filter_tables

        tables = wiki.tables("Mahogany Homes")
        drop = filter_tables(tables, drop_tables_only=True)
        # Drop-source style tables, if any.

    def test_infobox_tables_skipped(self):
        tables = wiki.tables("Dragon scimitar")
        # The Combat stats section has an Infobox Bonuses table that must be skipped.
        for t in tables:
            if t.css_class and "infobox" in t.css_class:
                pytest.fail("infobox table was not skipped")


# ═══════════════════════════════════════════════════════════════════
# Search & resolve
# ═══════════════════════════════════════════════════════════════════


class TestSearch:
    def test_resolve_fuzzy(self):
        assert wiki.resolve("dragon scimmy") == "Dragon scimitar"

    def test_search_returns_results(self):
        results = wiki.search("dragon scimitar", limit=3)
        assert len(results) >= 1
        assert any("Dragon scimitar" in r["title"] for r in results)


# ═══════════════════════════════════════════════════════════════════
# Subpages
# ═══════════════════════════════════════════════════════════════════


class TestSubpages:
    def test_sea_charting_subpages(self):
        subs = wiki.subpages("Sea charting")
        assert any("By oceans" in s for s in subs)
        assert any("All tasks" in s for s in subs)


# ═══════════════════════════════════════════════════════════════════
# Page info
# ═══════════════════════════════════════════════════════════════════


class TestPageInfo:
    def test_dragon_scimitar_info(self):
        info = wiki.page_info("Dragon scimitar")
        assert info.title == "Dragon scimitar"
        assert info.pageid > 0
        assert "Combat stats" in info.section_names() if hasattr(info, "section_names") else True
        names = [s.name for s in info.sections]
        assert "Combat stats" in names
        assert "Infobox Item" in info.infobox_templates
        assert "Infobox Bonuses" in info.infobox_templates
        assert info.table_count >= 5
