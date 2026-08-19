---
name: osrs-account
description: Query live Group Ironman stats, inventory, equipment, bank, rune pouch, seed vault, quests, diaries, position, and tracked unlocks through GIMClient. Use before asking the player for account state.
---

# OSRS account state

Ground account-dependent answers in a fresh `GIMClient` query.

## Workflow

1. If the question also depends on game facts or requirements, run
   `osrs-wiki` first. A pure account lookup can start here.
2. Create the client:

   ```python
   from osrs_math import GIMClient
   c = GIMClient()
   ```

3. Query only the state needed. Search for items with `c.bank(query)` because
   it combines bank, inventory, rune pouch, and equipment.
4. Check freshness and ambiguity before relying on the result. Ask the user
   only for goals, preferences, missing unlock data, or unavailable or stale
   state.
5. Pass the verified state to `osrs-math` or `osrs-dps` when calculation is
   required.

This workflow is complete when every account-dependent assumption is backed by
fresh client output or clearly identified as unavailable.

## Credentials

Keep tokens out of chat, files, and agent context. For onboarding, run
`python setup.py` from the project root so the user enters credentials directly
into the OS credential store. Follow `SETUP.md`.

## Reference triggers

- Read [references/gim-client.md](references/gim-client.md) for method behavior,
  credential resolution, quest codes, diary decoding, and sync caveats.
- Read [the CLI reference](../osrs-math/references/cli.md) for diary commands.
