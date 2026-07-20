# Wiki Extraction Pitfalls

## Drop sources and fields

- **Rare Drop Table coverage:** the bucket-backed `drop_sources()` returns every
  DropsLine for an item, including RDT/Gem-table sources. The Bucket RDT flag is
  sparsely populated, however, so many indirect rows are not labeled
  `via_rare_drop_table`; inspect provenance and rates when that distinction
  matters.
- **Citations:** `wiki.drops()` resolves numeric and named citation markers. The
  `citations` field contains the source text.
- **Machine fractions are comma-free:** `rarity` preserves display formatting
  such as `"2 × 1/1,024"`, while `rarity_fraction` and `per_roll_fraction` use
  canonical values such as `"1/1024"`. Feed machine fields to `osrs_math`.

## Pages, sections, and tables

- **Infoboxes omit many requirements.** Crafting and skill requirements often
  live in prose or level-up tables. Jewellery crafting requirements are
  commonly on the unstrung item page.
- **Resolve and search differ.** `wiki.resolve()` is fuzzy; `wiki.search()` is
  exact-prefix discovery. All normal lookups follow redirects.
- **Section names vary and may be duplicated.** Use `page_info()` and
  `section_indices()` first. When names are duplicated, pass `occurrence=N` or
  a numeric section index rather than silently accepting the first section.
- **Table indices are fragile.** Filter by section, caption, or CSS class; never
  rely on a table's numeric position.
- **Table-only sections:** `extract()` returns a marker directing callers to
  `tables()` or `drops()`. Follow it rather than treating the marker as prose.
- **Markdown rendering truncates long cells.** Use `Table.to_dicts()` or raw
  cell text when complete values matter; `to_markdown()` is for compact output.
- **Data may live on subpages.** `page_info()` does not discover them; call
  `wiki.subpages(title)` when expected data is absent.
- **Multi-word infobox templates:** use `wiki.infoboxes()` for automatic
  detection instead of guessing a shortened template name.

## Training pages

Members-only skill methods generally live on `"Skill training"`; skills with
F2P variants generally use `"Pay-to-play Skill training"`. Resolve and inspect
the current page before extracting a section.
