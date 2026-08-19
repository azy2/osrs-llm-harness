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

## Shooting-star recommendations

`star_finder.py` ranks the crowdsourced active-star feed using live GIM total
level, Mining level, and position data. It prioritizes mineable remaining star
lifetime against travel inconvenience, with a T3+ override for the player's
current location. Catch-all `other` locations are treated as a last resort;
for an 80–89 Mining player, a six- or seven-minute-old T9 is offered as an
imminent T8 before those fallback locations. If an `other` route (including an
imminent T8 at an `other` location) reaches the top two, the default output
expands from three to ten alternatives:

```sh
python3 star_finder.py
python3 star_finder.py --max-age 15 --count 5
```

The OSRSPortal response is shared through a local one-minute cache, matching
the website's refresh interval. Filtering and ranking do not make additional
requests. Failed requests use persistent exponential backoff and a bounded
stale-cache fallback.

### Plasma 6 widget

A panel widget using the same ranking logic lives at
`plasma/org.azy.shootingstars`. It starts empty and runs the JSON command only
when its **Refresh** button is pressed; opening the popup never refreshes data.
Install or update it for the current user with:

```sh
kpackagetool6 --type Plasma/Applet --install plasma/org.azy.shootingstars
kpackagetool6 --type Plasma/Applet --upgrade plasma/org.azy.shootingstars
```

Then enter panel edit mode, choose **Add Widgets**, and add **OSRS Shooting
Stars**. Its default command assumes this repository is at `~/Projects/osrs`;
the command can be changed from the widget's configuration dialog. The CLI's
machine-readable integration is also available directly:

```sh
python3 star_finder.py --json
```
