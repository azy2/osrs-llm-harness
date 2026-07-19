"""Edge-case tests discovered by probing random wiki pages.

These cover:
- Transcluded/template section indices like ``"T-1"`` (Mist rune)
- Navbox/messagebox tables skipped by default
- Infobox auto-detection across page types (Scenery, NPC, Spell, Music, …)
- Pages with no infobox, no sections, or wikitext that is only templates
"""

import pytest

from osrswiki import Wiki
from osrswiki.tables import parse_tables


wiki = Wiki()


# ═══════════════════════════════════════════════════════════════════
# Transcluded section indices ("T-1") must not crash
# ═══════════════════════════════════════════════════════════════════


class TestTranscludedSections:
    """Mist rune has a transcluded section with index "T-1" that broke int()."""

    def test_sections_does_not_crash(self):
        secs = wiki.sections("Mist rune")
        # Should not raise; returns a list of SectionInfo with int indices.
        for s in secs:
            assert isinstance(s.index, int)
        names = [s.name for s in secs]
        assert "Runecraft info" in names
        assert "Air Altar" in names

    def test_page_info_does_not_crash(self):
        info = wiki.page_info("Mist rune")
        assert info.title == "Mist rune"
        assert info.pageid > 0
        # The T-1 transcluded section's table still shows up in tables_in_sections
        # under its rendered heading name.
        assert info.table_count >= 10

    def test_extract_works_on_transcluded_page(self):
        text = wiki.extract("Mist rune")
        assert "combination runes" in text.lower()

    def test_tables_works_on_transcluded_page(self):
        tables = wiki.tables("Mist rune")
        assert len(tables) >= 10
        # The "Spells requiring both air and water runes" table from the
        # transcluded section is still discoverable.
        all_sections = {t.section for t in tables}
        assert any("Spells requiring" in (s or "") for s in all_sections)


# ═══════════════════════════════════════════════════════════════════
# Navbox / messagebox tables skipped by default
# ═══════════════════════════════════════════════════════════════════


class TestNavboxSkipping:
    def test_deep_down_has_no_navbox_tables(self):
        # Deep Down (music track) has 2 navbox tables (vteHaunted Mine, vteMusic)
        # that must be skipped by default, leaving only the Versions table.
        tables = wiki.tables("Deep Down")
        assert all(not t.is_navbox for t in tables)
        # Only content tables remain.
        sections = [t.section for t in tables]
        assert "Trivia" not in sections  # the navboxes lived under Trivia

    def test_navboxes_included_when_requested(self):
        tables = wiki.tables("Deep Down", include_navboxes=True)
        assert any(t.is_navbox for t in tables)

    def test_bank_table_varlamore_skips_navboxes(self):
        # Bank table (Varlamore) had 3 navbox tables (vteCivitas, vteAldarin,
        # vteQuetzacalli) that must be skipped, leaving the Locations table.
        tables = wiki.tables("Bank table (Varlamore)")
        assert all(not t.is_navbox for t in tables)
        # The content Locations table should remain.
        assert any(t.section == "Locations" and not t.is_navbox for t in tables)


# ═══════════════════════════════════════════════════════════════════
# Infobox auto-detection across page types
# ═══════════════════════════════════════════════════════════════════


class TestInfoboxAutoDetect:
    def test_scenery_page(self):
        boxes = wiki.infoboxes("Pool of ichor")
        assert "Infobox Scenery" in boxes
        assert boxes["Infobox Scenery"]["name"] == "Pool of ichor"

    def test_npc_page(self):
        boxes = wiki.infoboxes("Lasenna Rasputin")
        assert "Infobox NPC" in boxes
        assert boxes["Infobox NPC"]["name"] == "Lasenna Rasputin"

    def test_spell_page(self):
        boxes = wiki.infoboxes("Claws of Guthix")
        assert "Infobox Spell" in boxes
        assert boxes["Infobox Spell"]["name"] == "Claws of Guthix"

    def test_music_page(self):
        boxes = wiki.infoboxes("Deep Down")
        assert "Infobox Music" in boxes
        assert boxes["Infobox Music"]["name"] == "Deep Down"

    def test_item_page(self):
        boxes = wiki.infoboxes("Mist rune")
        assert "Infobox Item" in boxes

    def test_beta_page(self):
        boxes = wiki.infoboxes("PJ Timer Beta")
        assert "Infobox Beta" in boxes

    def test_date_page_has_no_infobox(self):
        # Date pages have no Infobox template.
        boxes = wiki.infoboxes("24 January")
        assert boxes == {}

    def test_multi_word_infobox_name(self):
        # "Infobox Combat Achievement" is a multi-word template name that
        # the old single-word detection regex missed.
        boxes = wiki.infoboxes("A Smashing Time")
        assert "Infobox Combat Achievement" in boxes
        assert boxes["Infobox Combat Achievement"]["name"] == "A Smashing Time"
        assert boxes["Infobox Combat Achievement"]["tier"] == "Medium"

    def test_page_info_detects_multi_word_infobox(self):
        info = wiki.page_info("A Smashing Time")
        assert "Infobox Combat Achievement" in info.infobox_templates


# ═══════════════════════════════════════════════════════════════════
# Pickpocketing drop tables (item-drops on non-monster pages)
# ═══════════════════════════════════════════════════════════════════


class TestPickpocketingDrops:
    def test_lasenna_pickpocket_drops(self):
        drops = wiki.drops("Lasenna Rasputin", section="Pickpocketing")
        assert len(drops) >= 5
        coins = [d for d in drops if d["name"] == "Coins"][0]
        assert coins["rarity"] == "109/132"
        assert coins["rarity_fraction"] == "109/132"
        assert "250" in coins["quantity"]

    def test_drops_fallback_returns_empty_not_error(self):
        # A page with no drop tables returns [], not an error.
        assert wiki.drops("Deep Down") == []


# ═══════════════════════════════════════════════════════════════════
# Fallback modes: degraded data is better than no data
# ═══════════════════════════════════════════════════════════════════


class TestFallbackModes:
    def test_date_page_still_returns_intro(self):
        # "24 January" has no infobox and only template wikitext, but the
        # intro/extract still return useful prose.
        intro = wiki.intro("24 January")
        assert "24 January" in intro
        assert "Rintra" in intro

    def test_date_page_tables_returns_calendar(self):
        tables = wiki.tables("24 January")
        assert len(tables) >= 1
        # Calendar table is kept (it's a wikitable, not a navbox).
        assert any(len(t.rows) >= 7 for t in tables)

    def test_wikitext_only_templates_still_has_html(self):
        # Even when wikitext is just {{templates}}, html() and extract()
        # return the rendered content.
        html = wiki.html("24 January")
        assert len(html) > 100
        assert "January" in wiki.extract("24 January")

    def test_unknown_infobox_returns_none_not_error(self):
        # Asking for an infobox template that doesn't exist returns None.
        assert wiki.infobox("Deep Down", "Infobox Item") is None
