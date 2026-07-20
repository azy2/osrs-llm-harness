---
name: osrs-account
description: Live Group Ironman account state through GIMClient. Must be used before asking about player stats, inventory, equipment, bank, quests, diaries, position, or tracked unlocks.
---

# OSRS Account State

Use live account data to ground recommendations. Check `GIMClient` before
asking the user for any state the client can expose. Ask only about intentions,
preferences, missing unlock data, or data that is unavailable or stale.

## Required workflow

1. If the answer depends on game mechanics or requirements, verify those facts
   with `osrs-wiki` first; skip this for a purely account-state lookup.
2. Import and initialize: `from osrs_math import GIMClient; c = GIMClient()`.
3. Query the narrowest relevant methods; use `c.bank(query)` for item searches
   because it merges bank, inventory, rune pouch, and equipment.
4. Mention that bank data updates only when the player opens their bank if a
   result is missing or appears stale.
5. Feed verified account state into `osrs-math` or `osrs-dps` as needed.

## Credential safety

Never ask for or accept an API token in chat, files, or agent context. For
onboarding, run `python setup.py` from the project root so the user enters the
secret directly into the OS credential store in a separate terminal. See
`SETUP.md` and the reference below.

## Reference

Read [references/gim-client.md](references/gim-client.md) for credential
resolution, all methods, quest codes, diary behavior, and synchronization
caveats.

Diary commands are documented in the
[osrs-math CLI reference](../osrs-math/references/cli.md).
