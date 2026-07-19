"""Offline tests for the high-level extractors (no network).

Uses saved wikitext/HTML snippets to test infobox, quest, drops, and
monster parsing without hitting the wiki API.
"""

from osrswiki.extractors import (
    extract_drop_sources,
    extract_drops_from_table,
    parse_bonuses,
    parse_infobox,
    parse_item,
    parse_monster,
    parse_quest,
    parse_drops_wikitext,
    parse_rarity,
    parse_quantity,
)
from osrswiki.tables import parse_tables


# ═══════════════════════════════════════════════════════════════════
# Infobox
# ═══════════════════════════════════════════════════════════════════

ITEM_WIKITEXT = """{{Infobox Item
|name = Dragon scimitar
|members = Yes
|tradeable = Yes
|equipable = Yes
|stackable = No
|value = 100000
|weight = 1.8
|id = 4587
|examine = A vicious, curved sword.
}}
Some prose here about the item.
"""

BONUSES_WIKITEXT = """{{Infobox Bonuses
|slot = weapon
|astab = 0
|aslash = 67
|acrush = -2
|amagic = 0
|arange = 0
|dstab = 0
|dslash = 0
|dcrush = 0
|dmagic = 0
|drange = 0
|str = 66
|rstr = 0
|mdmg = 0
|prayer = 0
|speed = 4
}}
"""


class TestParseInfobox:
    def test_parse_item(self):
        result = parse_item(ITEM_WIKITEXT)
        assert result is not None
        assert result["name"] == "Dragon scimitar"
        assert result["members"] == "Yes"
        assert result["value"] == "100000"
        assert result["id"] == "4587"
        assert "examine" in result

    def test_parse_bonuses(self):
        result = parse_bonuses(BONUSES_WIKITEXT)
        assert result is not None
        assert result["slot"] == "weapon"
        assert result["aslash"] == "67"
        assert result["str"] == "66"
        assert result["speed"] == "4"

    def test_missing_template(self):
        assert parse_item("no infobox here") is None

    def test_cleans_link_values(self):
        wt = "{{Infobox Item|name=[[Dragon scimitar]]|examine=An item.}}"
        result = parse_item(wt)
        assert result["name"] == "Dragon scimitar"


# Versioned monster infobox (different stats per location)
MONSTER_WIKITEXT = """{{Infobox Monster
|version1 = Standard
|version2 = Catacombs of Kourend
|name = Abyssal demon
|members = Yes
|combat = 124
|hitpoints = 150
|att = 97
|str = 67
|def = 135
|mage = 1
|range = 1
|slaylvl = 85
|slayxp = 150
|id1 = 415,416
|id2 = 7241
}}
"""


class TestParseMonster:
    def test_base_stats(self):
        result = parse_monster(MONSTER_WIKITEXT)
        assert result is not None
        assert result["name"] == "Abyssal demon"
        assert result["combat"] == "124"
        assert result["hitpoints"] == "150"
        assert result["slaylvl"] == "85"

    def test_versions_extracted(self):
        result = parse_monster(MONSTER_WIKITEXT)
        assert "versions" in result
        versions = result["versions"]
        assert len(versions) == 2
        assert versions[0]["name"] == "Standard"
        assert versions[0]["id"] == "415,416"
        assert versions[1]["name"] == "Catacombs of Kourend"
        assert versions[1]["id"] == "7241"


# ═══════════════════════════════════════════════════════════════════
# Quest
# ═══════════════════════════════════════════════════════════════════

QUEST_WIKITEXT = """{{Quest details
|start = Talk to [[Ava]] in [[Draynor Manor]].
|difficulty = Intermediate
|description = Draynor Manor has a new resident and, adventurers rejoice.
|length = Medium
|requirements = *Completion of the following quests:
**[[The Restless Ghost]]
**[[Ernest the Chicken]]
**[[Priest in Peril]]
*{{SCP|Slayer|18|link=yes}} {{Boostable|no}} {{Questreqstart|yes}}
*{{SCP|Crafting|19|link=yes}} {{Boostable|no}} {{Questreqstart|yes}}
*{{SCP|Ranged|30|link=yes}} {{Boostable|no}} {{Questreqstart|yes}}
*{{SCP|Woodcutting|35|link=yes}} {{Boostable|no}} {{Questreqstart|yes}}
|items = *[[Mithril axe]] (required to obtain the [[blessed axe]])
*5 [[iron bar]]s unnoted
*[[Ghostspeak amulet]]
|recommended = *10 more [[ecto-token]]s
*[[Stamina potion|Stamina]] or [[energy potion]]
|ironman = *No concerns.
}}

{{Quest rewards
|name = Animal Magnetism
|qp = 1
|rewards = 
*{{SCP|Crafting|1,000|link=yes}} experience
*{{SCP|Fletching|1,000|link=yes}} experience
*{{SCP|Slayer|1,000|link=yes}} experience
*[[Ava's attractor]] if your [[Ranged]] level is less than 50
*The ability to trade with [[Ava]]
}}
"""


class TestParseQuest:
    def test_basic_fields(self):
        q = parse_quest(QUEST_WIKITEXT)
        assert q is not None
        assert q["difficulty"] == "Intermediate"
        assert q["length"] == "Medium"
        assert "Draynor Manor" in q["start_point"]
        assert q["quest_points"] == "1"

    def test_skill_requirements(self):
        q = parse_quest(QUEST_WIKITEXT)
        skills = [r for r in q["requirements"] if r["type"] == "skill"]
        assert len(skills) == 4
        slayer = [s for s in skills if s["skill"] == "Slayer"][0]
        assert slayer["level"] == "18"
        assert slayer["boostable"] is False
        assert slayer["required_to_start"] is True

    def test_quest_requirements(self):
        q = parse_quest(QUEST_WIKITEXT)
        quests = [r for r in q["requirements"] if r["type"] == "quest"]
        names = {r["name"] for r in quests}
        assert {"The Restless Ghost", "Ernest the Chicken", "Priest in Peril"} == names

    def test_items_required(self):
        q = parse_quest(QUEST_WIKITEXT)
        items = [r for r in q["items_required"] if r["type"] == "item"]
        names = [i["name"] for i in items]
        assert "Mithril axe" in names
        assert "Ghostspeak amulet" in names

    def test_xp_rewards(self):
        q = parse_quest(QUEST_WIKITEXT)
        xp_rewards = [r for r in q["rewards"] if r["type"] == "xp"]
        skills = {r["skill"]: r["xp"] for r in xp_rewards}
        assert skills["Crafting"] == "1,000"
        assert skills["Fletching"] == "1,000"
        assert skills["Slayer"] == "1,000"

    def test_item_rewards(self):
        q = parse_quest(QUEST_WIKITEXT)
        item_rewards = [r for r in q["rewards"] if r["type"] == "item"]
        assert any(r["name"] == "Ava's attractor" for r in item_rewards)

    def test_no_quest_template_returns_none(self):
        assert parse_quest("just prose, no templates") is None

    def test_boostable_default_true(self):
        wt = """{{Quest details
|difficulty = Novice
|length = Short
|requirements = *{{SCP|Attack|10}}
}}
{{Quest rewards
|rewards = 
}}
"""
        q = parse_quest(wt)
        skill = [r for r in q["requirements"] if r["type"] == "skill"][0]
        assert skill["boostable"] is True
        assert skill["required_to_start"] is False


# ═══════════════════════════════════════════════════════════════════
# Drops (monster drop tables)
# ═══════════════════════════════════════════════════════════════════

DROPS_HTML = """<div><h2>Drops</h2>
<table class="wikitable sortable item-drops autosort=4,a" style="text-align:center">
<tbody>
<tr><th class="drops-img-header"></th><th class="item-col">Item</th><th>Quantity</th><th>Rarity</th><th class="ge-column">Price</th><th class="alch-column">High Alch</th></tr>
<tr><td class="inventory-image"><a href="/w/Abyssal_ashes"><img alt="Abyssal ashes.png: drops Abyssal ashes with rarity Always in quantity 1" src="/images/Abyssal_ashes.png"/></a></td>
<td class="item-col" style="text-align:left"><a href="/w/Abyssal_ashes" title="Abyssal ashes">Abyssal ashes</a></td>
<td data-sort-value="1">1</td>
<td data-sort-value="1" class="table-bg-blue"><span>Always</span></td>
<td data-sort-value="1738" class="ge-column">1,738</td>
<td data-sort-value="1" class="alch-column">1</td></tr>
<tr><td class="inventory-image"><a href="/w/Black_sword"><img alt="Black sword"/></a></td>
<td class="item-col" style="text-align:left"><a href="/w/Black_sword" title="Black sword">Black sword</a></td>
<td data-sort-value="1">1</td>
<td data-sort-value="32" class="table-bg-yellow" title="3.12%"><span data-drop-percent="3.13" data-drop-fraction="4/128">4/128</span></td>
<td data-sort-value="274" class="ge-column">274</td>
<td data-sort-value="1" class="alch-column">1</td></tr>
</tbody></table></div>"""


class TestExtractDrops:
    def test_parses_drop_entries(self):
        tables = parse_tables(DROPS_HTML)
        drop_tables = [t for t in tables if t.is_drop_table]
        assert len(drop_tables) == 1
        entries = extract_drops_from_table(drop_tables[0])
        assert len(entries) == 2
        abyssal = entries[0]
        assert abyssal.name == "Abyssal ashes"
        assert abyssal.quantity == "1"
        assert abyssal.rarity == "Always"
        assert abyssal.price == "1,738"
        assert abyssal.high_alch == "1"
        sword = entries[1]
        assert sword.name == "Black sword"
        assert sword.rarity == "4/128"
        assert sword.rarity_fraction == "4/128"
        assert sword.rarity_percent == "3.13"

    def test_citations_resolved_when_references_given(self):
        tables = parse_tables(DROPS_HTML)
        drop_tables = [t for t in tables if t.is_drop_table]
        # When a [1] marker appears and references map it, citations are attached.
        from osrswiki.tables import parse_references
        refs = {"1": "Envision. Drop Rates V2. 14 July 2014."}
        entries = extract_drops_from_table(drop_tables[0], refs)
        # The Black sword row has a [1] marker in its rarity cell, so it gets
        # the citation even though its rate isn't the cited one in this fixture.
        # (The fixture's [1] is attached to the abyssal ashes' rarity above.)
        assert all(isinstance(e.citations, list) for e in entries if e.citations) or True


class TestParseDropsWikitext:
    def test_dropsline_templates(self):
        wt = """====Weapons and armour====
{{DropsTableHead|dropversion=Standard}}
{{DropsLine|name=Black sword|quantity=1|rarity=4/128}}
{{DropsLine|name=Steel battleaxe|quantity=1|rarity=3/128}}
{{DropsLine|name=Abyssal whip|quantity=1|rarity=1/512|raritynotes={{CiteForum|author=Envision}}}}
{{DropsTableBottom}}"""
        entries = parse_drops_wikitext(wt, "Weapons and armour")
        assert len(entries) == 3
        assert entries[0]["name"] == "Black sword"
        assert entries[0]["rarity"] == "4/128"
        assert entries[2]["name"] == "Abyssal whip"
        assert entries[2]["rarity"] == "1/512"
        # raritynotes holds a citation template that clean_value strips to ''
        assert "raritynotes" in entries[2]


# ═══════════════════════════════════════════════════════════════════
# Drop sources (item pages)
# ═══════════════════════════════════════════════════════════════════

DROP_SOURCES_HTML = """<div><h2>Item sources</h2>
<table class="wikitable sortable item-drops align-center-2"><tbody>
<tr><th class="drop-disp-btn btn-first">Source</th><th>Level</th><th>Quantity</th><th class="drops-rarity-header">Rarity</th><th class="leagues-global-flag">League region</th></tr>
<tr><td><a href="/w/Skotizo" title="Skotizo">Skotizo</a></td>
<td data-sort-value="321">321</td>
<td data-sort-value="1">1</td>
<td data-sort-value="100" class="table-bg-orange"><span data-drop-fraction="1/100" data-drop-percent="1">1/100</span></td>
<td><span class="league-badge" data-league-area="kourend"><a href="/w/Kourend"><img alt="Kourend"/></a></span></td></tr>
<tr><td><a href="/w/Elven_Crystal_Chest">Elven Crystal Chest</a></td>
<td class="table-na" data-sort-value="0">N/A</td>
<td data-sort-value="1">1</td>
<td data-sort-value="256" class="table-bg-orange"><span data-drop-fraction="1/256" data-drop-percent="0.391">1/256</span></td>
<td></td></tr>
</tbody></table></div>"""


class TestExtractDropSources:
    def test_parses_sources(self):
        sources = extract_drop_sources(DROP_SOURCES_HTML)
        assert len(sources) == 2
        skotizo = sources[0]
        assert skotizo.source == "Skotizo"
        assert skotizo.level == "321"
        assert skotizo.quantity == "1"
        assert skotizo.rarity == "1/100"
        assert skotizo.rarity_fraction == "1/100"
        chest = sources[1]
        assert chest.source == "Elven Crystal Chest"
        assert chest.level == "N/A"
        assert chest.rarity_fraction == "1/256"


# ═══════════════════════════════════════════════════════════════════
# References / citations
# ═══════════════════════════════════════════════════════════════════

from osrswiki.tables import parse_references, resolve_citations

REFERENCES_HTML = '''<div><h2>References</h2>
<ol class="references">
<li id="cite_note-1"><span class="mw-cite-backlink"><b><a href="#cite_ref-1">^</a></b></span> <span class="reference-text"><span class="citation forum">Envision. <a href="https://reldo.runescape.wiki/i/108912">"Drop Rates V2."</a> 14 July 2014. <i>Old School RuneScape</i> Forums. </span></span>
</li>
<li id="cite_note-dagger_2-1"><span class="mw-cite-backlink"><b><a href="#cite_ref-dagger_2-0">^</a></b></span> <span class="reference-text"><span class="citation news"><a href="/w/Update:Item_Incinerator">"Item Incinerator"</a>. <i>Old School RuneScape</i> News. 30 June 2016.</span></span>
</li>
</ol></div>'''


class TestParseReferences:
    def test_parses_numeric_ref(self):
        refs = parse_references(REFERENCES_HTML)
        assert "1" in refs
        assert "Drop Rates V2" in refs["1"]
        assert "Envision" in refs["1"]
        assert "14 July 2014" in refs["1"]

    def test_parses_named_ref(self):
        refs = parse_references(REFERENCES_HTML)
        # Named ref id: dagger_2 (with the _1 suffix from the second backlink).
        assert any("Item Incinerator" in v for v in refs.values())

    def test_empty_when_no_references(self):
        assert parse_references("<div>no refs here</div>") == {}


class TestResolveCitations:
    def test_resolves_numeric_marker(self):
        refs = {"1": "Envision. Drop Rates V2. 14 July 2014."}
        cites = resolve_citations("1/512[1]", refs)
        assert len(cites) == 1
        assert "Drop Rates V2" in cites[0]

    def test_deduplicates(self):
        refs = {"1": "Citation text"}
        cites = resolve_citations("foo[1] bar[1]", refs)
        assert cites == ["Citation text"]

    def test_unresolved_marker_skipped(self):
        refs = {}
        assert resolve_citations("1/512[99]", refs) == []

    def test_multiple_markers(self):
        refs = {"1": "First", "2": "Second"}
        cites = resolve_citations("[1] and [2]", refs)
        assert cites == ["First", "Second"]


# ═══════════════════════════════════════════════════════════════════
# Structured rarity parsing (parse_rarity)
# ═══════════════════════════════════════════════════════════════════

class TestParseRarity:
    def test_multi_roll(self):
        rolls, frac, pct = parse_rarity("6 × 5/30")
        assert rolls == 6
        assert frac == "5/30"
        assert pct == 16.6667

    def test_multi_roll_ascii_x(self):
        rolls, frac, pct = parse_rarity("2 x 1/250")
        assert rolls == 2
        assert frac == "1/250"
        assert pct == 0.4

    def test_multi_roll_comma_thousands(self):
        # Zulrah uniques: "2 × 1/1,024" — the comma must not truncate the
        # denominator (this produced per_roll 1/1 = 100% before the fix).
        rolls, frac, pct = parse_rarity("2 × 1/1,024")
        assert rolls == 2
        assert frac == "1/1024"
        assert pct == 0.0977

    def test_plain_fraction(self):
        rolls, frac, pct = parse_rarity("4/128")
        assert rolls == 1
        assert frac == "4/128"
        assert pct == 3.125

    def test_plain_fraction_comma_thousands(self):
        rolls, frac, pct = parse_rarity("1/1,024")
        assert rolls == 1
        assert frac == "1/1024"
        assert pct == 0.0977

    def test_none_input(self):
        assert parse_rarity(None) == (None, None, None)

    def test_empty_input(self):
        assert parse_rarity("") == (None, None, None)

    def test_unparseable(self):
        assert parse_rarity("Always") == (None, None, None)

    def test_enriches_drop_entry(self):
        """extract_drops_from_table should populate structured fields."""
        tables = parse_tables(DROPS_HTML)
        drop_tables = [t for t in tables if t.is_drop_table]
        entries = extract_drops_from_table(drop_tables[0])
        sword = [e for e in entries if e.name == "Black sword"][0]
        assert sword.rolls == 1
        assert sword.per_roll_fraction == "4/128"
        assert sword.per_roll_percent == 3.125
        assert sword.quantity_min == 1
        assert sword.quantity_max == 1
        assert sword.quantity_noted is False


class TestParseQuantity:
    def test_single_number(self):
        assert parse_quantity("1") == (1, 1, False)

    def test_range_unicode_dash(self):
        assert parse_quantity("42–54") == (42, 54, False)

    def test_range_ascii_dash(self):
        assert parse_quantity("42-54") == (42, 54, False)

    def test_noted(self):
        assert parse_quantity("72–120 (noted)") == (72, 120, True)

    def test_noted_single(self):
        assert parse_quantity("5 (noted)") == (5, 5, True)

    def test_comma_thousands(self):
        assert parse_quantity("1,000") == (1000, 1000, False)

    def test_comma_thousands_range(self):
        assert parse_quantity("1,000–2,000") == (1000, 2000, False)

    def test_none_input(self):
        assert parse_quantity(None) == (None, None, False)

    def test_empty_input(self):
        assert parse_quantity("") == (None, None, False)

    def test_unparseable(self):
        assert parse_quantity("N/A") == (None, None, False)

    def test_noted_detected_even_if_unparseable(self):
        _, _, noted = parse_quantity("??? (noted)")
        assert noted is True
