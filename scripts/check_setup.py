#!/usr/bin/env python3
"""First-run environment check for the OSRS LLM harness (see SETUP.md).

Checks every component the harness needs and prints actionable remediation
for anything missing. Exit code 0 = fully set up, 1 = something needs work.

    python3 scripts/check_setup.py
"""

from __future__ import annotations

import importlib
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # project packages import from the working tree

# Windows consoles default to a legacy code page (e.g. cp1252) that can't encode
# the ✓/✗/⚠/→ status glyphs below — force UTF-8 so the checker runs there too.
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

BUNDLE = ROOT / "dps_calc" / "sidecar.bundle.mjs"
VENDOR = ROOT / "vendor" / "osrs-dps-calc"
CALC_REV = "c3831b09b78a24a639d04a1a45f484eaad810d00"

# Remediation differs by OS: Linux/macOS provision the toolchain through the Nix
# dev shell (flake.nix + .envrc); native Windows installs Python/Node directly.
WIN = os.name == "nt"
BUILD_CMD = "python dps_calc\\build.py" if WIN else "./dps_calc/build.sh"
# How to get python + numpy/scipy/pytest onto PATH.
PY_FIX = (
    "install Python >= 3.10 from python.org, then `pip install numpy scipy pytest`"
    if WIN else
    "enter the dev shell: `nix develop` (or `direnv allow`); "
    "flake.nix provides python3+numpy+scipy+pytest. "
    "If Nix is unavailable, ask the user how to install them."
)
NODE_FIX = (
    "install Node.js from nodejs.org and ensure it is on PATH"
    if WIN else
    "enter the dev shell: `nix develop` — flake.nix provides nodejs_22"
)
TOOLS_FIX = (
    "install with npm (e.g. `npm i -g yarn esbuild`) or use npx"
    if WIN else
    "enter the dev shell: `nix develop`"
)

FAILURES: list[str] = []
WARNINGS: list[str] = []


def ok(msg: str) -> None:
    print(f"  ✓ {msg}")


def fail(msg: str, fix: str) -> None:
    print(f"  ✗ {msg}")
    print(f"      → {fix}")
    FAILURES.append(msg)


def warn(msg: str, fix: str = "") -> None:
    print(f"  ⚠ {msg}")
    if fix:
        print(f"      → {fix}")
    WARNINGS.append(msg)


def check_python() -> None:
    print("\n[1] Python environment")
    v = sys.version_info
    if v >= (3, 10):
        ok(f"python {v.major}.{v.minor}.{v.micro}")
    else:
        fail(f"python {v.major}.{v.minor} is too old", PY_FIX)
    for mod in ("numpy", "scipy", "pytest"):
        try:
            m = importlib.import_module(mod)
            ok(f"{mod} {getattr(m, '__version__', '')}")
        except ImportError:
            fail(f"{mod} not installed", PY_FIX)


def check_libraries() -> None:
    print("\n[2] Project libraries")
    try:
        import osrswiki  # noqa: F401
        ok("osrswiki imports")
    except Exception as e:
        fail(f"osrswiki import failed: {e}", "run from the project root")
    try:
        import osrs_math as m
        assert m.at_least_one(1000, 1 / 512) > 0.85
        ok("osrs_math imports and computes")
    except Exception as e:
        fail(f"osrs_math sanity check failed: {e}", "run `python3 -m pytest tests/test_osrs_math.py` for details")
    # Wiki reachability (warn-only: offline work is possible via cache)
    try:
        from osrswiki import Wiki
        Wiki().search("Abyssal whip", limit=1)
        ok("osrs.wiki API reachable")
    except Exception as e:
        warn(f"osrs.wiki API unreachable: {e}",
             "live lookups will fail; cached data still works. Check network.")


def check_dps_calc() -> None:
    print("\n[3] DPS calculator (osrsdps)")
    node = shutil.which("node")
    if node:
        ok(f"node on PATH ({node})")
    else:
        fail("node not on PATH (needed to run the sidecar)", NODE_FIX)
        return  # no point checking further
    if not VENDOR.exists():
        fail("vendor/osrs-dps-calc not cloned",
             f"git clone https://github.com/weirdgloop/osrs-dps-calc vendor/osrs-dps-calc && "
             f"cd vendor/osrs-dps-calc && git checkout {CALC_REV} && yarn install")
    else:
        ok("vendor/osrs-dps-calc present")
    if not BUNDLE.exists():
        fail("dps_calc/sidecar.bundle.mjs not built",
             f"{BUILD_CMD} (needs esbuild — from node_modules/npx, or the Nix dev shell)")
    else:
        ok("sidecar bundle present")
        try:
            from osrsdps import DpsClient
            with DpsClient(idle_ms=30_000) as c:
                r = c.ping()
            ok(f"sidecar responds (calc rev {r.get('calcRev', '?')[:8]})")
        except Exception as e:
            fail(f"sidecar ping failed: {e}",
                 f"rebuild: {BUILD_CMD}; then re-run this check")
    for tool, why in (("yarn", "vendor dependency installs"), ("esbuild", "sidecar rebuilds")):
        if shutil.which(tool):
            ok(f"{tool} on PATH ({why})")
        else:
            warn(f"{tool} not on PATH (only needed for {why})", TOOLS_FIX)


def check_gim() -> None:
    print("\n[4] Group Ironman tracker (GIMClient)")
    onboard = "python scripts/gim_onboard.py"
    try:
        from osrs_math import GIMClient
        from osrs_math.groupiron import MissingCredentialsError
    except Exception as e:
        fail(f"osrs_math import failed: {e}", "see check [2]")
        return
    try:
        c = GIMClient()
    except MissingCredentialsError:
        fail("GIM credentials not configured",
             "run `python setup.py` (safe for agents) — it opens the "
             "interactive onboarding in a new terminal window; the USER enters "
             "the group name, API token, and player RSN there, stored in the "
             "OS credential store (never in code, files, or chat — an agent "
             "must not collect the token itself). Headless/CI: set the "
             "GIM_GROUP / GIM_TOKEN / GIM_PLAYER env vars. See SETUP.md step 3.")
        return
    try:
        data = c.fetch()
        ok(f"live fetch works — player '{data['username']}' "
           f"(group '{c.group}', configured player '{c.player or '(first member)'}')")
    except Exception as e:
        fail(f"GIMClient live fetch failed: {e}",
             f"credentials are configured but the fetch failed — likely a wrong "
             f"group/token/RSN or no network. Have the user re-run `{onboard}` "
             "to correct them. See SETUP.md step 3.")


def main() -> int:
    print("OSRS LLM harness — setup check")
    check_python()
    check_libraries()
    check_dps_calc()
    check_gim()
    print()
    if FAILURES:
        print(f"SETUP INCOMPLETE — {len(FAILURES)} problem(s) above need fixing. "
              f"See SETUP.md, and ask the user for anything you can't fix yourself.")
        return 1
    if WARNINGS:
        print(f"Set up with {len(WARNINGS)} warning(s) — usable, but review the ⚠ lines.")
        return 0
    print("All checks passed — the harness is fully set up. 🎉")
    return 0


if __name__ == "__main__":
    sys.exit(main())
