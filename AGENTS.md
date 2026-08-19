# OSRS project instructions

Use this file as the always-on router. Before acting, read every matching
`SKILL.md` under `.agents/skills/`; the skill files work in any agent harness.

## Route the task

| Task depends on | Read |
|---|---|
| Current Wiki facts, requirements, mechanics, or methods | `.agents/skills/osrs-wiki/SKILL.md` |
| Player stats, items, quests, diaries, position, or unlocks | `.agents/skills/osrs-account/SKILL.md` |
| Probability, drops, sets, XP, ticks, yield, or banked XP | `.agents/skills/osrs-math/SKILL.md` |
| Max hit, accuracy, DPS, TTK, specials, gear, or incoming damage | `.agents/skills/osrs-dps/SKILL.md` |
| Code changes, debugging, review, setup, cache, or tests | `.agents/skills/osrs-development/SKILL.md` |

For combined questions, work in this order:

1. Verify game facts with the Wiki.
2. Load the player's current account state.
3. Run math or DPS with those verified inputs.
4. Use math again for downstream kills, drops, XP, or time estimates.

## Evidence boundary

Treat memory as unverified for every OSRS fact. Query the live Wiki before
stating item or monster stats, rates, requirements, mechanics, XP rates, or
training methods. If the Wiki is absent or ambiguous, report that limit.

The tested formulas and XP table in `osrs_math` are trusted implementations,
not sources for current game inputs. Verify the selected model and investigate
surprising results.

## Player context

The user is an experienced, efficiency-minded ironman. Discuss ticks, DPS,
grind math, and tradeoffs directly.

- Give practical gather, craft, kill, or activity routes for supplies. The
  Grand Exchange is not an acquisition route.
- Include untradeables and one-time activity rewards when they matter.
- GE `price` may represent rarity or utility. Use `high_alch` for realizable
  alch GP; pass it explicitly to `osrs_math.expected_gp`.
- Check `GIMClient` before asking for account state. Ask the user for goals,
  preferences, or state the client cannot provide reliably.

## Secrets

Keep Group Ironman credentials in the OS credential store. For onboarding,
follow `SETUP.md` and run `python setup.py`, which collects the token outside
agent context. Environment variables are a headless or CI fallback and do not
belong in committed files.

## Repository boundary

Keep source changes and persistent artifacts in this repository. Temporary
one-off scripts may use the operating system's temporary directory. Preserve
cross-platform support and avoid dependencies on a specific agent, model,
chat product, or harness.

Use the active Nix/direnv environment on Linux or macOS and `python3` directly.
Follow `SETUP.md` for native Windows or provisioning choices. Use a quoted
heredoc or temporary file for nontrivial one-off Python.

## Tooling gaps

Record each new, reusable tooling failure in `TOOLING_GAPS.md` as soon as it is
confirmed. Search for the same root cause first, update existing entries, and
leave documented behavior out of the log. Prefer a reusable library fix over a
manual workaround. When fixed, update the original entry and retain its
history. The exact criteria and template are in
`.agents/skills/osrs-development/references/testing.md`.
