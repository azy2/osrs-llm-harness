# Development and Testing Reference

## Running Python scripts in this project

This project ships a `flake.nix` + `.envrc` (direnv). After `direnv allow` has activated the environment, or from inside `nix develop`, **`python3` plus `numpy`/`scipy`/`pytest` — and `node`, `yarn`, `esbuild` for the DPS sidecar — are already on `PATH`**; no `nix-shell` wrapper is needed. Verify with `which python3` (it resolves to a `nix/store/.../python3-*/bin/python3`). The `osrswiki`, `osrs_math`, and `osrsdps` packages import directly from the working directory.

**Never wrap inline Python in `nix-shell -p python3 --run 'python3 -c "..."'`** in this project — single-quoted inline `-c` code breaks on f-string braces/quotes, parentheses in strings, box-drawing characters, and format specifiers like `%8,d`, costing 4–5 retries per non-trivial script. Use one of these instead, in order of preference:

```sh
# 1. Quoted heredoc — disables ALL shell interpolation, so braces/quotes/
#    box-chars/format-specs are safe. Default for one-off scripts.
python3 << 'PYEOF'
import osrs_math as m
from osrswiki import Wiki
w = Wiki()
print(m.at_least_one(1000, 1/512))
print(f"dict: {dict(a=[1,2,3])}  box: ┌─┐  fmt: {1234567:>8,d}")
PYEOF

# 2. OS-temporary file — for anything disposable you'll re-run or edit.
#    Create it with the available file-writing tool, then run it:
python3 /tmp/probe.py
```

Reserve `python3 -c "one liner"` for genuinely trivial one-liners (no braces, quotes, or special characters).

**On native Windows (no Nix dev shell):** there's no `nix develop`/direnv, so invoke
the interpreter as `python` (the `python3` name is often a Microsoft Store stub) and
use a real temporary directory instead of `/tmp` (which doesn't exist) — e.g.
`%TEMP%` for disposable scripts. The heredoc form is a POSIX-shell feature; in
PowerShell/cmd, write the script to a file and run it. Everything else (the wiki
client, math library, GIMClient, and the DPS sidecar) works identically — see the
"Native Windows" section of SETUP.md.

---

## Test commands

Run focused tests while iterating and the full suite before finishing:

```sh
python3 -m pytest tests/path_or_test.py
python3 -m pytest tests/
```

On native Windows use `python` if `python3` is unavailable. See `SETUP.md` for
first-run provisioning and DPS sidecar build instructions.

## Tooling Failures & Gaps Log

Maintain a running log of new, unexpected, reusable tool failures, wrong/missing data, and missing capabilities. This file is the backlog for future development work on the tooling itself, not a transcript of expected warnings or user-state limitations.

**File:** `TOOLING_GAPS.md` (project root, next to this `AGENTS.md`).

### How to use it

- **Append, don't overwrite.** Each entry is one failure/gap. Keep old entries — they're the history of what's been fixed and what hasn't.
- **Check first.** Search the log for the tool, page, or symptom. Update an existing entry when it has the same root cause instead of adding a duplicate.
- **Log genuine gaps promptly.** When a parser chokes on a page, a drop rate is missing, `GIMClient` returns unexpectedly inconsistent data, a math function gives a surprising answer, or you have to route around a tool with raw `curl`/`grep`, record it before moving on.
- **Do not log expected behavior.** An unopened bank being stale, a documented ambiguous-section warning, invalid user input, or an already-recorded issue is not a new tooling gap unless the documented behavior itself is wrong.
- **One entry per failure.** If the same root cause hits three pages, that's one entry listing all three pages, not three entries.
- **Be specific.** Include: the exact input (page title, function call, args), what you expected, what you got, and any workaround you used to answer the user anyway.
- **Note when fixed.** When you fix a gap (in `osrswiki/`, `osrs_math/`, or the cache), update the entry with `**Fixed:** <date> — <one-line fix>` rather than deleting it. The history is useful.

### Entry template

```markdown
### YYYY-MM-DD — <short title>

- **Tool:** osrswiki.drops / osrs_math.coupon_collector_* / GIMClient.bank / ...
- **Input:** `wiki.drops("Some Boss", section="Weird table")`
- **Expected:** list of drop entries with rarity_fraction
- **Got:** `[]` (empty) — the section uses a non-standard table class
- **Workaround:** parsed `wiki.wikitext(...)` `{{DropsLine}}` calls manually
- **Status:** open
- **Fixed:** (leave blank until fixed; then: `YYYY-MM-DD — added X parser fallback`)
```

### What to log (non-exhaustive)

- A wiki page where `extract()` returns UI boilerplate instead of content (should've used `tables()`).
- A drop rate that's missing or wrong in `wiki.drops()` output.
- An infobox the auto-detector (`infoboxes()`) missed.
- A monster/item page with no standard infobox.
- `GIMClient` returning data inconsistent with its reported synchronization state.
- A quest the API can't resolve (`quest_name()` returns `Quest #N`).
- An `osrs_math` function that gives a surprising or wrong answer (include the exact call).
- A needed function that doesn't exist yet (a gap to fill).
- Anytime you fall back to raw `curl`, `grep`, or hand-parsing because the tool wouldn't do the job — that's a gap by definition.

### Why this matters

The tools are the leverage that makes this project work. Every routed-around failure is a future tax — the same page or pattern will bite again next session. Logging them turns one-off pain into a concrete, fixable backlog. **When you fix a gap, fix it in the library — don't route around it.** The investment pays off every future session.
