---
name: osrs-wiki
description: Verify live OSRS item and monster stats, drop rates, quest requirements, mechanics, XP rates, and training methods with structured Wiki extraction. Use for every factual OSRS claim.
---

# OSRS Wiki

Treat remembered OSRS facts as unverified. Use the live Wiki through the local
`osrswiki` client, and report missing or ambiguous evidence instead of guessing.

## Workflow

1. Create the client:

   ```python
   from osrswiki import Wiki
   wiki = Wiki()
   ```

2. Resolve the canonical title with `wiki.resolve(query)`.
3. Inspect `wiki.page_info(title)` before extracting from a large or unfamiliar
   page.
4. Extract only the relevant section or call the matching structured method.
5. If normal extraction is absent or wrong, inspect raw HTML, wikitext,
   subpages, or Bucket data in that order as appropriate.
6. Record any new, reusable client or parser failure in `TOOLING_GAPS.md` after
   checking for the same root cause.

The lookup is complete when each factual input has a current Wiki result and
the correct page, section, and version are resolved. Pass those values to
`osrs-math` or `osrs-dps`; never replace them with memory.

## Reference triggers

- Read [references/api.md](references/api.md) for discovery, extraction,
  structured methods, tables, caching, and the full API.
- Read [references/bucket.md](references/bucket.md) for drop fields, source
  fields, or custom Bucket queries.
- Read [references/pitfalls.md](references/pitfalls.md) when extraction is
  surprising, versions or sections are ambiguous, or normal methods fail.
