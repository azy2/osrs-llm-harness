---
name: osrs-wiki
description: Live OSRS Wiki lookup and structured extraction. Must be used for item stats, drop rates, quest requirements, mechanics, monster stats, training methods, and all other factual OSRS claims.
---

# OSRS Wiki

Never answer factual OSRS questions from memory. Verify them against the live
Wiki with the project's `osrswiki` client. If data is absent or ambiguous, say
so rather than guessing.

## Required workflow

1. Import and initialize: `from osrswiki import Wiki; wiki = Wiki()`.
2. Resolve the canonical page with `wiki.resolve(query)`.
3. Discover its structure with `wiki.page_info(title)` before extraction.
4. Extract only the relevant section or use the appropriate structured method.
5. Use raw HTML, wikitext, subpages, or Bucket only after normal methods fail.
6. Log new, unexpected, reusable client/parser failures or workarounds in
   `TOOLING_GAPS.md` after checking for an existing entry; do not log documented
   expected behavior.

Structured game data from this skill is the input to `osrs-math` and
`osrs-dps`; do not substitute remembered values.

## References

- Read [references/api.md](references/api.md) for discovery, the complete API,
  tables, and standard extraction.
- Read [references/bucket.md](references/bucket.md) for drop fields, source
  fields, and custom Bucket queries.
- Read [references/pitfalls.md](references/pitfalls.md) when extraction is
  surprising or fails, and before handling unusual tables or versions.
