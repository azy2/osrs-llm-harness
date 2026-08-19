# Development and testing reference

## Project environment

The checked-in `flake.nix` and `.envrc` provide Python, NumPy, SciPy, pytest,
Node, Yarn, and esbuild. Once direnv is active, or from `nix develop`, run
`python3` directly. The working-tree packages `osrswiki`, `osrs_math`, and
`osrsdps` import without installation.

For a nontrivial one-off script, use a quoted heredoc:

```sh
python3 << 'PYEOF'
import osrs_math as m
from osrswiki import Wiki

wiki = Wiki()
print(m.at_least_one(1000, 1 / 512))
PYEOF
```

The quoted delimiter disables shell interpolation. Use an OS temporary file
when the script needs repeated edits. Reserve `python3 -c` for simple one-line
expressions.

On native Windows, follow `SETUP.md`. The interpreter may be `python`, POSIX
heredocs are unavailable, and disposable scripts belong under `%TEMP%`.

## Tests

Run the narrowest relevant test while iterating:

```sh
python3 -m pytest tests/path_or_test.py
```

Before finishing a change, run the full relevant suite when practical:

```sh
python3 -m pytest tests/
```

Use `python` on native Windows if `python3` is unavailable. Report any check
that cannot run and the best substitute you used.

## Tooling-gap log

`TOOLING_GAPS.md` is the durable backlog for reusable failures in the Wiki
client, math library, account client, DPS integration, and cache. It is not a
session transcript.

Log a gap when all of these are true:

- The behavior is unexpected or a needed capability is missing.
- The problem is reusable beyond the current answer.
- It is not already documented or logged under the same root cause.

Examples include a parser rejecting a valid Wiki structure, wrong or absent
drop data, an unrecognized infobox, inconsistent fresh account data, a wrong or
surprising math result, or a required fallback to raw requests or manual
parsing. An intentionally stale unopened bank, a documented ambiguous-section
warning, and invalid user input are not gaps.

Search the log before adding an entry. Keep one entry per root cause and list
all affected inputs there. Record the exact call, expected result, actual
result, workaround, and status. When the gap is fixed, add the date and fix to
the original entry; retain the history.

```markdown
### YYYY-MM-DD: short title

- **Tool:** `osrswiki.drops`
- **Input:** `wiki.drops("Some Boss", section="Weird table")`
- **Expected:** Drop entries with `rarity_fraction`.
- **Got:** `[]`; the parser ignored a nonstandard table class.
- **Workaround:** Parsed the relevant `{{DropsLine}}` calls from wikitext.
- **Status:** Open.
- **Fixed:** Leave blank until fixed, then add `YYYY-MM-DD: one-line fix`.
```

A logged workaround does not replace a reusable fix. Put the fix in the
library when the task authorizes code changes.
