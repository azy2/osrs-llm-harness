# OSRS Agent Toolkit

A shareable, cross-platform toolkit for live Old School RuneScape Wiki data,
Group Ironman account state, probability/XP calculations, and headless Wiki DPS
calculations.

## Setup

Read [`SETUP.md`](SETUP.md), or ask any coding agent to read it and walk through
the checks. Secrets are entered directly into the operating system credential
store and must never be pasted into chat or committed.

## Agent instructions

All agents should begin with [`AGENTS.md`](AGENTS.md). It contains the short,
always-on safety and routing policy. Detailed capability documentation uses the
portable Agent Skills layout under [`.agents/skills/`](.agents/skills/):

- `osrs-wiki` — live factual lookups and extraction
- `osrs-account` — live `GIMClient` account state
- `osrs-math` — probability, drops, XP, ticks, yield, and banking math
- `osrs-dps` — combat and gear calculations
- `osrs-development` — project development and tests

The skills are ordinary Markdown and relative links. Automatic Agent Skills
discovery is optional; an agent can always follow the explicit paths in
`AGENTS.md`. The project does not require a particular model provider, chat
product, or agent harness.
