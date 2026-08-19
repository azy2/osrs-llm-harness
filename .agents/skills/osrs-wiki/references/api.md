# osrswiki API reference

```python
from osrswiki import Wiki
wiki = Wiki()
```

Methods cache successful responses on disk under `wiki_cache/` for one hour by
default. Pass `cached=False` for a fresh fetch or call
`wiki.api.clear_cache()`. Redirects are followed. Missing pages and API errors
raise `PageNotFound` or `ApiError` and are not cached.

Structured item, monster, and drop data comes from the Wiki's Bucket store when
available. Prose, sections, and arbitrary tables use rendered HTML or wikitext.

## Discovery sequence

1. Resolve the page:

   ```python
   title = wiki.resolve("dragon scimmy")
   ```

2. Inspect its structure:

   ```python
   info = wiki.page_info(title)
   ```

   Check sections, children, table counts, infobox templates, intro,
   categories, and disambiguation status. A parent section may contain no
   direct content when its children hold the data.

3. Extract the smallest relevant target:

   ```python
   wiki.intro(title)
   wiki.extract(title, section="Experience costs")
   ```

   A table-only section returns a marker that points to `tables()` or
   `drops()`. Follow it.

4. Choose a structured parser when the answer is tabular:

   ```python
   wiki.drops(title)
   wiki.drops(title, section="Weapons and armour")
   wiki.drop_sources(title)
   wiki.item_data(title)
   wiki.monster_data(title)
   wiki.tables(title, section="Experience costs")
   wiki.item(title)
   wiki.bonuses(title)
   wiki.monster(title)
   wiki.quest(title)
   ```

5. Use `html`, `wikitext`, `subpages`, or raw Bucket queries only when the
   normal path is absent or wrong.

## Page and section methods

| Method | Result and use |
|---|---|
| `wiki.search(query, limit=10)` | Exact-prefix discovery results with title, page ID, snippet, word count, and timestamp. |
| `wiki.resolve(query)` | Fuzzy canonical title, following redirects. |
| `wiki.canonicalize(title)` | Canonical title for an exact input. |
| `wiki.page_info(title)` | `PageInfo` with section tree, infoboxes, intro, categories, table count, and disambiguation status. |
| `wiki.sections(title)` | `SectionInfo` list with index, name, anchor, level, table count, and children. Transcluded section indices are omitted. |
| `wiki.section_index(title, name, occurrence=None)` | One case-insensitive section index. It uses substring fallback and returns the first match unless an occurrence is supplied. |
| `wiki.section_indices(title, name)` | All matching indices, useful for repeated headings. |
| `wiki.intro(title)` | Lead prose. |
| `wiki.extract(title, section=None, occurrence=None)` | Clean prose or a marker for a table-only section. |
| `wiki.html(title, section=None, occurrence=None)` | Rendered HTML fallback. |
| `wiki.wikitext(title, section=None, occurrence=None)` | Raw wikitext fallback for templates and Lua modules. |
| `wiki.subpages(title)` | Subpage titles. `page_info()` does not discover these. |
| `wiki.category_members(category, limit=100)` | Pages in a category; the `Category:` prefix is optional. |
| `wiki.backlinks(title, limit=100)` | Pages linking to a title. |
| `wiki.embedded_in(template, limit=100)` | Pages transcluding a template. |

## Tables and infoboxes

| Method | Result and use |
|---|---|
| `wiki.tables(title, section=, occurrence=None, caption=, css_class=, drop_tables_only=, include_navboxes=)` | Parsed content tables with stable semantic filters. |
| `wiki.infobox(title, template="Infobox Item")` | One named infobox or `None`. |
| `wiki.infoboxes(title)` | Every detected infobox, keyed by template name. Use this when the template name is uncertain. |
| `wiki.quest(title)` | Parsed quest requirements, rewards, difficulty, length, and series. |
| `wiki.monster(title)` | Parsed monster infobox and versions. |
| `wiki.item(title)` | Parsed item infobox. Crafting and skill requirements often live elsewhere. |
| `wiki.bonuses(title)` | Equipment bonuses, slot, and attack speed. |

A `Table` exposes `rows`, `headers`, `data_rows`, `caption`, `section`,
`css_class`, `is_drop_table`, and `is_navbox`. Use `to_dicts()` for complete
cell values and `to_markdown(max_col_width=120)` for compact display. Markdown
output truncates long cells unless `max_col_width=None`.

Filter tables with `filter_tables(...)` or the arguments to `wiki.tables()`.
Numeric table positions are not stable when editors reorder a page.

## Structured data and Bucket

| Method | Result and use |
|---|---|
| `wiki.drops(title, section=None, version=None)` | Drop entries. Whole-page calls use Bucket and return versioned rows with alch values. Section calls parse HTML and include GE prices when present. |
| `wiki.drop_sources(title, include_rdt=True)` | Every source for an item, including Rare and Gem Drop Table sources when Bucket data exists. The rendered-table fallback contains direct sources only. |
| `wiki.item_data(title)` | Typed Bucket item rows, including ID, high alch, value, weight, tradeability, buy limit, quest, and league region. |
| `wiki.monster_data(title)` | Typed Bucket monster rows, including combat stats, Slayer data, max hit, speed, attributes, and version. |
| `wiki.bucket_query(bucket_name)` | Validated builder with `where(field, value)`, `where(field, operator, value)`, `select(...)`, `limit(n)`, and `run()`. |
| `wiki.bucket_run(lua_query)` | Raw Bucket Lua query. The string must end in `.run()`. |

Read [bucket.md](bucket.md) for exact fields and raw query examples.
