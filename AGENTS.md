# OSRS Project Instructions

These are the always-on project rules. Detailed, task-specific documentation is
stored as portable Agent Skills under `.agents/skills/`. The skills are plain
Markdown: read the matching `SKILL.md` directly before acting, whether or not
the current agent harness supports automatic skill discovery.

## Factual accuracy: never trust memory

**Never answer factual OSRS questions from memory.** Jagex changes the game and
training data becomes stale. Before stating item stats, drop rates, quest or
skill requirements, mechanics, monster stats, XP rates, training methods, or
other game facts:

1. Read `.agents/skills/osrs-wiki/SKILL.md`.
2. Query the live Wiki with the project `osrswiki` client.
3. If the result is absent or ambiguous, say so rather than guessing.

Approximations are allowed only when their inputs were verified against the
Wiki. Prefer the tested formulas and universal XP table in `osrs_math` over
hand calculations, but verify the selected model and investigate surprising
output. The game-data inputs to those formulas are never trusted from memory.

## User context: experienced ironman

The user is an experienced ironman who prioritizes efficiency. Match that level:
discuss ticks, DPS, grind math, and tradeoffs directly without explaining basic
game concepts.

- Never recommend or assume buying anything from the Grand Exchange.
- When a conventional method depends on buying supplies, provide the practical
  ironman gather/craft/kill/activity path and its real efficiency tradeoffs.
- Account for untradeables and one-time activity rewards.
- GE `price` may be discussed as a rarity/utility value proxy, not as an
  acquisition method. `high_alch` is realizable GP. `osrs_math.expected_gp`
  defaults to `price` and falls back to `high_alch`; request `high_alch`
  explicitly when calculating realizable alch value.

## Live account state

For questions involving the player's stats, inventory, equipment, bank, rune
pouch, seed vault, quests, diaries, or position:

1. Read `.agents/skills/osrs-account/SKILL.md`.
2. Check live `GIMClient` data before asking the user.
3. Ask only when the client cannot provide the information or its data is stale.

The client cannot reveal goals or preferences, so ask when needed about intent,
next targets, AFK versus active preferences, enjoyment, or genuinely missing
constraints/unlocks.

## Routing and order of operations

Read every skill relevant to the task; tasks commonly require more than one.

| Need | Read first |
|---|---|
| Wiki facts, requirements, mechanics, training methods | `.agents/skills/osrs-wiki/SKILL.md` |
| Player/account state | `.agents/skills/osrs-account/SKILL.md` |
| Probability, drops, sets, XP, ticks, yield, banked XP | `.agents/skills/osrs-math/SKILL.md` |
| DPS, accuracy, max hit, TTK, gear comparison | `.agents/skills/osrs-dps/SKILL.md` |
| Code changes, debugging, setup, tests | `.agents/skills/osrs-development/SKILL.md` |

For questions that combine factual game data, account state, and calculations:

1. Wiki: verify current game facts and constants.
2. Account: ground the answer in live levels, items, quests, and diaries.
3. Math or DPS: calculate with the verified inputs.
4. Math again when converting DPS into kills/hour, drops/hour, or grind time.

## Credentials and secrets

Never ask the user to paste an API token into chat and never place credentials
in project files. Group Ironman credentials belong in the OS credential store.
For onboarding, follow `SETUP.md` and run `python setup.py`, which lets the user
enter the token outside agent context. Environment variables are only a
headless/CI escape hatch and must not be committed.

## Development and portability

- Keep source changes, reorganization work, and persistent project artifacts
  inside this repository. Disposable one-off scripts may use the operating
  system's temporary directory; do not commit them or place project files
  elsewhere without approval.
- The project must remain shareable across machines, operating systems, agent
  harnesses, and model providers. Do not depend on Pi, Claude, ChatGPT, or any
  product-specific feature. Agent Skills here are documentation, not tools.
- Linux/macOS uses the checked-in Nix flake and direnv environment. Native
  Windows setup is documented in `SETUP.md`.
- In the Nix/direnv environment, use `python3` directly. For nontrivial one-off
  Python, use a quoted heredoc or an OS-temporary scratch file rather than a
  fragile `python3 -c` command.
- Do not silently install dependencies. Follow `SETUP.md` and ask the user when
  provisioning requires a choice.

## Tooling failures and gaps

Immediately record new, unexpected, reusable tooling deficiencies in
`TOOLING_GAPS.md`: parser failures, missing/wrong data, unexplained stale
account data, surprising math results, or necessary manual workarounds. Check
for an existing entry first and update it instead of creating a duplicate. Do
not log documented behavior such as an intentionally stale unopened bank or a
known ambiguous-section warning unless the behavior itself is wrong. Include
the exact call, expected result, actual result, workaround, and status. Fix
reusable gaps in the library rather than repeatedly routing around them. When
fixed, update the original entry with the date and fix; never delete the
history. The complete template and policy are in
`.agents/skills/osrs-development/references/testing.md`.
