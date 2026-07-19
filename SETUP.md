# SETUP.md — first-run setup

Instructions for setting up this project on a fresh machine or onboarding a
new user. **If you are an LLM agent: follow these steps in order, verify each
one, and ask the user for anything you can't do yourself** (don't guess
credentials, don't install things silently — propose the fix and let the
user confirm).

## Step 1 — Verify the environment

```sh
python3 scripts/check_setup.py
```

This checks everything below and prints a `→` remediation line for each
failure. Work through the failures top to bottom; re-run the script after
each fix. Exit code 0 means done.

What it checks, and the fixes:

1. **Python environment** — `python3` ≥ 3.10 with `numpy`, `scipy`,
   `pytest`. This project ships `flake.nix` + `.envrc`, so the fix is almost
   always: **`nix develop`** (or `direnv allow` if direnv is set up). If Nix
   is unavailable, **stop and ask the user** how they want to install Python
   dependencies — do not improvise installs.
2. **Project libraries** — `osrswiki` / `osrs_math` import (run from the
   project root) and the osrs.wiki API is reachable (warning-only if
   offline; cached data still works).
3. **DPS calculator** — `node`, `yarn`, `esbuild` on PATH (all provided by
   `flake.nix`), the vendored calc repo present, and the sidecar bundle
   built and responding. See Step 2 if these fail.
4. **Group Ironman tracker** — a live `GIMClient` fetch. See Step 3 if
   this fails.

## Step 2 — DPS calculator sidecar

Only needed if check `[3]` fails. The DPS engine is the OSRS Wiki's
calculator ([weirdgloop/osrs-dps-calc](https://github.com/weirdgloop/osrs-dps-calc)),
vendored at a pinned rev and bundled into a single self-contained file:

```sh
# 1. Vendor the calc at the pinned rev
git clone https://github.com/weirdgloop/osrs-dps-calc vendor/osrs-dps-calc
cd vendor/osrs-dps-calc
git checkout 32815ff6cd2dfdd4fb6e17491f5cfdba7ba809d1
yarn install
cd ../..

# 2. Build the sidecar bundle (~5MB, game data included; gitignored, regenerable)
./dps_calc/build.sh
```

Both `vendor/` and `dps_calc/sidecar.bundle.mjs` are gitignored — this step
is required on every fresh clone. Re-run `python3 scripts/check_setup.py`
to confirm the sidecar pings.

### Updating the calc to a newer upstream rev

1. `cd vendor/osrs-dps-calc && git fetch && git checkout <new-rev> && yarn install`
2. Update `CALC_REV` in `dps_calc/sidecar.mts` (and the rev string in
   `scripts/check_setup.py` and this file)
3. `./dps_calc/build.sh`
4. `python3 -m pytest tests/test_osrsdps.py` — the known-value tests pin the
   seam against the calc's own test suite; a breaking upstream change fails
   loudly here

## Step 3 — Group Ironman credentials (per-user)

`GIMClient` reads live account data from groupiron.men. It needs **three
values — ask the user for them** (never guess):

| Value | Where the user finds it |
|-------|------------------------|
| **Group name** | Their group on groupiron.men (the URL slug, e.g. `PocketRat`) |
| **Group token** | groupiron.men group settings / API token — the same token their RuneLite Group Ironman Tracker plugin uses (a UUID) |
| **Player name (RSN)** | Their in-game display name, exactly as shown on groupiron.men |

Then create the file **`gim_credentials.json`** at the project root (it is
gitignored — the token is a secret and must never be committed) with
those three values:

```json
{
  "group": "<group name>",
  "token": "<token uuid>",
  "player": "<player rsn>"
}
```

`GIMClient` reads this file automatically at import time. Environment
variables (`GIM_GROUP`, `GIM_TOKEN`, `GIM_PLAYER`) take precedence over
the file when set, and per-call overrides
(`GIMClient(group=..., token=..., player=...)`) override both — handy for
switching players within the same group without editing the file.

Verify with check `[4]` of the setup script — it does a live fetch and
prints the player it resolved. A "No player data for ..." error means one
of the three values is wrong (most often the RSN spelling); a "GIM
credentials not configured" error means the file is missing or empty.

> **Privacy note:** `gim_credentials.json` is gitignored and holds a
> secret token — never commit it. The repo owner keeps their own copy
> locally; a new user creates their own from the template above.

## Step 4 — Run the test suite

```sh
python3 -m pytest tests/
```

Everything should pass. Wiki-dependent tests hit the network on first run
and cache afterwards; `TestGIMClient` tests hit the live groupiron.men API
(so Step 3 must be done first).

## Done

Read `AGENTS.md` for how to use the tools (wiki client, math library, DPS
calculator, live account data).
