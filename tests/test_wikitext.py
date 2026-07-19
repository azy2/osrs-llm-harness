"""Offline tests for the wikitext template parser (no network)."""

import pytest

from osrswiki import wikitext as wt


class TestFindTemplate:
    def test_simple_template(self):
        text = "before {{Infobox Item|name=Foo}} after"
        span = wt.find_template(text, "Infobox Item")
        assert span is not None
        s, e = span
        assert text[s:e] == "{{Infobox Item|name=Foo}}"

    def test_not_found(self):
        assert wt.find_template("no templates here", "Infobox Item") is None

    def test_word_boundary(self):
        # "Infobox Item bonus" should not match "Infobox Item"
        text = "{{Infobox Item bonus|x=1}}"
        # Actually it WILL match at the boundary because there's a space after...
        # but our regex uses (?![^\s|}]) so "Item bonus" won't match "Item".
        span = wt.find_template(text, "Infobox Item")
        assert span is None

    def test_nested_template_in_value(self):
        text = "{{Infobox Item|name={{plink|Foo|Foo Bar}}|value=5}}"
        span = wt.find_template(text, "Infobox Item")
        assert span is not None
        s, e = span
        assert text[s:e] == text

    def test_case_insensitive(self):
        text = "{{infobox item|name=Foo}}"
        span = wt.find_template(text, "Infobox Item")
        assert span is not None


class TestSplitParams:
    def test_named_params(self):
        body = "Infobox Item|name=Foo|value=5"
        params = wt.split_template_params(body)
        keys = {k for k, _ in params}
        # First token is the name (no key).
        assert ("name", "Foo") in params
        assert ("value", "5") in params

    def test_pipe_inside_nested_template(self):
        body = "T|desc={{plink|Item|txt=Display}}|qty=1"
        params = wt.split_template_params(body)
        named = {k: v for k, v in params}
        assert named.get("desc") == "{{plink|Item|txt=Display}}"
        assert named.get("qty") == "1"

    def test_pipe_inside_link(self):
        body = "T|link=[[Page|Display]]|x=1"
        params = wt.split_template_params(body)
        named = {k: v for k, v in params}
        assert named.get("link") == "[[Page|Display]]"
        assert named.get("x") == "1"

    def test_positional_params(self):
        body = "SCP|Slayer|18|link=yes"
        params = wt.split_template_params(body)
        positional = [v for k, v in params if k is None]
        named = {k: v for k, v in params}
        assert positional == ["Slayer", "18"]
        assert named.get("link") == "yes"


class TestParseTemplate:
    def test_multiline_template(self):
        text = """{{Infobox Item
|name = Dragon scimitar
|members = Yes
|value = 100000
}}"""
        result = wt.parse_template(text, "Infobox Item")
        assert result is not None
        assert "Dragon scimitar" in result["name"]
        assert result["members"] == "Yes"

    def test_returns_none_when_missing(self):
        assert wt.parse_template("nothing here", "Infobox Item") is None


class TestCleanValue:
    def test_strips_links(self):
        assert wt.clean_value("[[Dragon scimitar]]") == "Dragon scimitar"
        assert wt.clean_value("[[Dragon scimitar|scimmy]]") == "scimmy"

    def test_strips_bold_italic(self):
        assert wt.clean_value("'''bold''' and ''italic''") == "bold and italic"

    def test_strips_refs(self):
        assert wt.clean_value("foo<ref>bar</ref> baz") == "foo baz"
        assert wt.clean_value("foo<ref name=x/> baz") == "foo baz"

    def test_strips_comments(self):
        assert wt.clean_value("foo<!-- hidden --> bar") == "foo bar"

    def test_resolves_coins(self):
        assert "100000 coins" in wt.clean_value("{{Coins|100000}}")

    def test_resolves_plink(self):
        # plink|page|display → display
        assert wt.clean_value("{{plink|Item|Display name}}") == "Display name"

    def test_strips_file_embeds(self):
        assert wt.clean_value("[[File:foo.png|200px]] text") == "text"

    def test_resolves_scp(self):
        assert wt.clean_value("{{SCP|Slayer|18}}") == "18 Slayer"

    def test_collapses_whitespace(self):
        assert wt.clean_value("foo\n\n   bar\t baz") == "foo bar baz"

    def test_empty(self):
        assert wt.clean_value("") == ""
        assert wt.clean_value("   ") == ""


class TestIterTemplates:
    def test_yields_all_templates(self):
        text = "{{A|x=1}} text {{B|y=2}}"
        names = [n for n, _, _, _ in wt.iter_templates(text)]
        assert names == ["A", "B"]

    def test_nested_templates_not_duplicated(self):
        # Top-level template; nested one is part of the body, not iterated separately.
        text = "{{Outer|{{Inner|x=1}}}}"
        names = [n for n, _, _, _ in wt.iter_templates(text)]
        assert names == ["Outer"]
