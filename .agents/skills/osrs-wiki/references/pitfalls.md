# Wiki extraction pitfalls

## Resolve the right target

- `wiki.resolve()` is fuzzy and follows redirects. `wiki.search()` is
  exact-prefix discovery.
- Section names vary and can repeat. Inspect `page_info()` and
  `section_indices()`, then pass `occurrence=N` or a resolved numeric section
  index when needed.
- Parent sections may hold no direct content because their child sections hold
  the data.
- Data may live on a subpage. Call `wiki.subpages(title)` when expected content
  is missing; `page_info()` does not list subpages.
- Members training methods usually live on `Skill training`. Skills with F2P
  variants often use `Pay-to-play Skill training`. Resolve and inspect the
  current page before extracting.

## Choose the right parser

- An infobox does not contain every requirement. Crafting and skill
  requirements often appear in prose or level-up tables; jewellery crafting
  requirements commonly appear on the unstrung item page.
- Use `wiki.infoboxes()` when the template name is uncertain. Guessing a short
  name fails for some multi-word templates.
- A table-only `extract()` call returns a marker pointing to `tables()` or
  `drops()`. Treat the marker as routing information.
- Filter tables by section, caption, or CSS class. Numeric positions change
  when Wiki editors reorder the page.
- `Table.to_markdown()` truncates long cells by default. Use `to_dicts()` or
  raw cell text when every value matters.

## Interpret drop data carefully

- Bucket-backed `drop_sources()` includes Rare and Gem Drop Table rows, but the
  Wiki's RDT flag is sparse. Inspect provenance and rates when direct versus
  indirect source matters.
- `wiki.drops()` resolves numeric and named citations into `citations`.
- `rarity` preserves display text such as `2 × 1/1,024`.
  `rarity_fraction` and `per_roll_fraction` are canonical and comma-free; use
  those fields with `osrs_math`.
- Whole-page drops may contain several source versions. Filter to the intended
  version before aggregating rates or value.
