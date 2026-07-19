"""Offline tests for the HTML table parser (no network).

Covers colspan/rowspan, headers, drop tables, infobox skipping,
section association, markdown rendering, and dict serialization.
"""

from osrswiki.tables import parse_tables, filter_tables


def _table_html(body: str, css: str = "wikitable") -> str:
    return f'<div class="mw-parser-output"><table class="{css}">{body}</table></div>'


class TestBasicTable:
    def test_simple_table(self):
        html = _table_html(
            "<tr><th>A</th><th>B</th></tr>"
            "<tr><td>1</td><td>2</td></tr>"
        )
        tables = parse_tables(html)
        assert len(tables) == 1
        t = tables[0]
        assert t.headers == ["A", "B"]
        assert len(t.data_rows) == 1
        assert [c.text for c in t.data_rows[0]] == ["1", "2"]

    def test_no_header_row(self):
        html = _table_html(
            "<tr><td>1</td><td>2</td></tr>"
            "<tr><td>3</td><td>4</td></tr>"
        )
        t = parse_tables(html)[0]
        assert t.headers == []
        assert len(t.rows) == 2
        assert [c.text for c in t.rows[0]] == ["1", "2"]

    def test_to_dicts_with_headers(self):
        html = _table_html(
            "<tr><th>Name</th><th>Level</th></tr>"
            "<tr><td>Abyssal demon</td><td>124</td></tr>"
        )
        t = parse_tables(html)[0]
        d = t.to_dicts()
        assert d == [{"name": "Abyssal demon", "level": "124"}]

    def test_to_dicts_no_headers(self):
        html = _table_html("<tr><td>1</td><td>2</td></tr>")
        t = parse_tables(html)[0]
        assert t.to_dicts() == [{"col0": "1", "col1": "2"}]

    def test_markdown_output(self):
        html = _table_html(
            "<tr><th>A</th><th>B</th></tr>"
            "<tr><td>1</td><td>2</td></tr>"
        )
        md = parse_tables(html)[0].to_markdown()
        assert "| A | B |" in md
        assert "| --- | --- |" in md
        assert "| 1 | 2 |" in md

    def test_markdown_truncates_long_cells_with_ellipsis(self):
        long = "x" * 200
        html = _table_html(f"<tr><th>A</th></tr><tr><td>{long}</td></tr>")
        t = parse_tables(html)[0]
        md = t.to_markdown()  # default max_col_width=120
        assert "…" in md
        assert "x" * 200 not in md

    def test_markdown_no_truncation_when_none(self):
        long = "x" * 200
        html = _table_html(f"<tr><th>A</th></tr><tr><td>{long}</td></tr>")
        md = parse_tables(html)[0].to_markdown(max_col_width=None)
        assert "x" * 200 in md

    def test_to_dicts_returns_full_untruncated_text(self):
        long = "1 Antique lamp worth 2,500 experience in any skill above 30"
        html = _table_html(f"<tr><th>Rewards</th></tr><tr><td>{long}</td></tr>")
        d = parse_tables(html)[0].to_dicts()[0]
        assert d["rewards"] == long


class TestColspanRowspan:
    def test_colspan(self):
        html = _table_html(
            "<tr><th colspan=2>Header</th></tr>"
            "<tr><td>1</td><td>2</td></tr>"
        )
        t = parse_tables(html)[0]
        assert len(t.rows) == 2
        # colspan=2 fills both spanned columns with the same text.
        assert [c.text for c in t.rows[0]] == ["Header", "Header"]

    def test_rowspan(self):
        html = _table_html(
            "<tr><td rowspan=2>A</td><td>1</td></tr>"
            "<tr><td>2</td></tr>"
        )
        t = parse_tables(html)[0]
        assert len(t.rows) == 2
        assert [c.text for c in t.rows[0]] == ["A", "1"]
        assert [c.text for c in t.rows[1]] == ["A", "2"]

    def test_rowspan_and_colspan(self):
        html = _table_html(
            "<tr><td rowspan=2 colspan=2>A</td><td>1</td></tr>"
            "<tr><td>2</td></tr>"
        )
        t = parse_tables(html)[0]
        assert [c.text for c in t.rows[0]] == ["A", "A", "1"]
        assert [c.text for c in t.rows[1]] == ["A", "A", "2"]


class TestInfoboxSkipping:
    def test_infobox_skipped(self):
        html = (
            '<table class="infobox"><tr><td>layout junk</td></tr></table>'
            + _table_html("<tr><td>data</td></tr>")
        )
        tables = parse_tables(html)
        assert len(tables) == 1
        assert tables[0].rows[0][0].text == "data"

    def test_navbox_skipped_by_default(self):
        html = (
            '<table class="navbox hlist nowraplinks"><tr><td>nav junk</td></tr></table>'
            + _table_html("<tr><td>data</td></tr>")
        )
        tables = parse_tables(html)
        assert len(tables) == 1
        assert tables[0].rows[0][0].text == "data"

    def test_messagebox_skipped_by_default(self):
        html = (
            '<table class="messagebox stub navigation-not-searchable"><tr><td>stub</td></tr></table>'
            + _table_html("<tr><td>data</td></tr>")
        )
        tables = parse_tables(html)
        assert len(tables) == 1

    def test_navbox_included_when_requested(self):
        html = (
            '<table class="navbox"><tr><td>nav junk</td></tr></table>'
            + _table_html("<tr><td>data</td></tr>")
        )
        tables = parse_tables(html, include_navboxes=True)
        assert len(tables) == 2
        assert tables[0].is_navbox is True
        assert tables[1].is_navbox is False


class TestDropTable:
    def test_data_attributes_captured(self):
        html = _table_html(
            '<tr><th>Item</th><th>Quantity</th><th>Rarity</th></tr>'
            '<tr><td class="item-col"><a href="/w/Whip">Abyssal whip</a></td>'
            '<td data-sort-value="1">1</td>'
            '<td data-sort-value="512" class="table-bg-green">'
            '<span data-drop-fraction="1/512" data-drop-percent="0.2">1/512</span></td></tr>',
            css="wikitable sortable item-drops",
        )
        t = parse_tables(html)[0]
        assert t.is_drop_table is True
        rows = t.data_rows
        assert rows[0][0].text == "Abyssal whip"
        assert rows[0][1].sort_value == "1"
        assert rows[0][2].drop_fraction == "1/512"
        assert rows[0][2].drop_percent == "0.2"

    def test_edit_section_links_stripped(self):
        html = (
            '<h2><span class="mw-headline" id="Drops">Drops</span>'
            '<span class="mw-editsection"><span class="mw-editsection-bracket">[</span>'
            '<a href="/w/Page?section=1">edit</a>'
            '<span class="mw-editsection-bracket">]</span></span></h2>'
            + _table_html("<tr><td>data</td></tr>")
        )
        t = parse_tables(html)[0]
        # The section name should NOT include the edit link text.
        assert t.section == "Drops"
        assert "edit" not in t.section


class TestSectionAssociation:
    def test_heading_tracked(self):
        html = (
            '<h2 id="Combat">Combat stats</h2>'
            + _table_html("<tr><td>x</td></tr>")
            + '<h2 id="Drops">Drops</h2>'
            + _table_html("<tr><td>y</td></tr>")
        )
        tables = parse_tables(html)
        assert len(tables) == 2
        assert tables[0].section == "Combat stats"
        assert tables[1].section == "Drops"


class TestFiltering:
    def test_filter_by_section(self):
        html = (
            '<h2>A</h2>' + _table_html("<tr><td>1</td></tr>")
            + '<h2>B</h2>' + _table_html("<tr><td>2</td></tr>")
        )
        tables = parse_tables(html)
        filtered = filter_tables(tables, section="A")
        assert len(filtered) == 1
        assert filtered[0].section == "A"

    def test_filter_by_css_class(self):
        t1 = _table_html("<tr><td>x</td></tr>", css="lighttable")
        t2 = _table_html("<tr><td>y</td></tr>", css="wikitable item-drops")
        tables = parse_tables(t1 + t2)
        assert len(filter_tables(tables, css_class="item-drops")) == 1

    def test_filter_drop_tables(self):
        t1 = _table_html("<tr><td>x</td></tr>", css="wikitable")
        t2 = _table_html("<tr><td>y</td></tr>", css="wikitable item-drops")
        tables = parse_tables(t1 + t2)
        assert len(filter_tables(tables, drop_tables_only=True)) == 1
