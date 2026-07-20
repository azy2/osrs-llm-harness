# SETUP.md — first-run setup

Instructions for setting up this project on a fresh machine or onboarding a
new user. **If you are an LLM agent: follow these steps in order, verify each
one, and ask the user for anything you can't do yourself** (don't guess
credentials, don't install things silently — propose the fix and let the
user confirm).

## Platform: Linux/macOS (Nix) vs native Windows

The project runs on both. The toolchain is provisioned differently per OS, but
the check script and the Python code are the same:

- **Linux / macOS (recommended):** use the Nix dev shell. `flake.nix` + `.envrc`
  put `python3`, `numpy`/`scipy`/`pytest`, and `node`/`yarn`/`esbuild` on PATH via
  `nix develop` (or `direnv allow`). This is also how WSL2 users should run it.
- **Native Windows (no Nix):** install the toolchain directly —
  1. Python 3.10+ from [python.org](https://www.python.org/) (tick "Add to PATH"),
     then `pip install numpy scipy pytest`.
  2. Node.js LTS from [nodejs.org](https://nodejs.org/) (bundles `npx`). For the
     sidecar's one-time vendor step you also need `yarn`
     (`corepack enable` or `npm i -g yarn`).
  3. Build the sidecar with **`python dps_calc\build.py`** (the cross-platform
     builder — no bash/Nix needed; it finds esbuild via `node_modules`/`npx`).

`scripts\check_setup.py` prints OS-appropriate remediation on both. Everywhere
below that shows `nix develop` / `./dps_calc/build.sh`, the Windows equivalent is
"install the tool directly" / `python dps_calc\build.py`.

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
./dps_calc/build.sh          # Linux/macOS (delegates to build.py; pulls esbuild from Nix)
# or, on any OS incl. native Windows:
python dps_calc/build.py     # cross-platform; resolves esbuild via node_modules/npx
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

`GIMClient` reads live account data from groupiron.men. It needs three
values: the **group name** (the groupiron.men URL slug), the **group API
token** (groupiron.men group settings — the same UUID the RuneLite Group
Ironman Tracker plugin uses; **this is a secret**), and the **player RSN**
(in-game display name, exactly as shown on groupiron.men).

Credentials live in the **OS credential store** — Windows Credential
Manager on Windows, the Secret Service keyring (gnome-keyring / KWallet,
via libsecret's `secret-tool`, which the Nix dev shell provides) on
Linux — never in code, config files, or a chat transcript. Onboard with:

```sh
python setup.py
```

This opens `scripts/gim_onboard.py` in a **new terminal window**, which
prompts the user for the three values (token input is hidden, never
echoed or printed), writes them to the credential store, and verifies
with a live fetch. The onboarding script can also be run directly in any
terminal (`python scripts/gim_onboard.py`; Windows: `py
scripts\gim_onboard.py`); `--status` shows whether credentials exist
(never the token); `--delete` removes them.

**If you are an LLM agent:** you may run `python setup.py` — it only
opens a window on the user's desktop; the credentials go from the user's
keyboard to the credential store without passing through you. Do NOT run
`gim_onboard.py` yourself and do NOT ask the user to paste the token
into the conversation — the token must never enter your context (the
script detects a non-interactive stdin and refuses anyway). After the
user finishes in the window, re-run the setup check.

Resolution order per field: `GIMClient(group=..., token=..., player=...)`
args → `GIM_GROUP` / `GIM_TOKEN` / `GIM_PLAYER` env vars → the credential
store. The env vars are the escape hatch for CI and headless machines
without a keyring daemon — never put the token in a file.

Verify with check `[4]` of the setup script — it does a live fetch and
prints the player it resolved. A "No player data for ..." error means one
of the three values is wrong (most often the RSN spelling); re-run the
onboarding script to correct them.

## Step 4 — Run the test suite

```sh
python3 -m pytest tests/
```

Everything should pass. Wiki-dependent tests hit the network on first run
and cache afterwards; `TestGIMClient` tests hit the live groupiron.men API
(so Step 3 must be done first).

## Done

Read `AGENTS.md` for the always-on project rules and task routing. Detailed
portable documentation is under `.agents/skills/`; follow the matching
`SKILL.md` and its relative references for the wiki client, math library, DPS
calculator, live account data, or development workflow.
