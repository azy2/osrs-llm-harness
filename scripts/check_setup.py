#!/usr/bin/env python3
"""First-run environment check for the OSRS LLM harness (see SETUP.md).

Checks every component the harness needs and prints actionable remediation
for anything missing. Exit code 0 = fully set up, 1 = something needs work.

    python3 scripts/check_setup.py
"""

from __future__ import annotations

import importlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # project packages import from the working tree

BUNDLE = ROOT / "dps_calc" / "sidecar.bundle.mjs"
VENDOR = ROOT / "vendor" / "osrs-dps-calc"
CALC_REV = "32815ff6cd2dfdd4fb6e17491f5cfdba7ba809d1"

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
        fail(f"python {v.major}.{v.minor} is too old", "python >= 3.10 required (flake.nix provides it)")
    for mod in ("numpy", "scipy", "pytest"):
        try:
            m = importlib.import_module(mod)
            ok(f"{mod} {getattr(m, '__version__', '')}")
        except ImportError:
            fail(f"{mod} not installed",
                 "enter the dev shell: `nix develop` (or `direnv allow`); "
                 "flake.nix provides python3+numpy+scipy+pytest. "
                 "If Nix is unavailable, ask the user how to install them.")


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
        fail("node not on PATH (needed to run the sidecar)",
             "enter the dev shell: `nix develop` — flake.nix provides nodejs_22")
        return  # no point checking further
    if not VENDOR.exists():
        fail("vendor/osrs-dps-calc not cloned",
             f"git clone https://github.com/weirdgloop/osrs-dps-calc vendor/osrs-dps-calc && "
             f"cd vendor/osrs-dps-calc && git checkout {CALC_REV} && yarn install")
    else:
        ok("vendor/osrs-dps-calc present")
    if not BUNDLE.exists():
        fail("dps_calc/sidecar.bundle.mjs not built",
             "./dps_calc/build.sh (needs esbuild — provided by flake.nix)")
    else:
        ok("sidecar bundle present")
        try:
            from osrsdps import DpsClient
            with DpsClient(idle_ms=30_000) as c:
                r = c.ping()
            ok(f"sidecar responds (calc rev {r.get('calcRev', '?')[:8]})")
        except Exception as e:
            fail(f"sidecar ping failed: {e}",
                 "rebuild: ./dps_calc/build.sh; then re-run this check")
    for tool, why in (("yarn", "vendor dependency installs"), ("esbuild", "sidecar rebuilds")):
        if shutil.which(tool):
            ok(f"{tool} on PATH ({why})")
        else:
            warn(f"{tool} not on PATH (only needed for {why})",
                 "enter the dev shell: `nix develop`")


def check_gim() -> None:
    print("\n[4] Group Ironman tracker (GIMClient)")
    try:
        from osrs_math import GIMClient
        from osrs_math.groupiron import DEFAULT_GROUP, DEFAULT_PLAYER
        c = GIMClient()
        data = c.fetch()
        ok(f"live fetch works — player '{data['username']}' "
           f"(group '{DEFAULT_GROUP}', configured player '{DEFAULT_PLAYER}')")
    except Exception as e:
        fail(f"GIMClient live fetch failed: {e}",
             "ask the user for their group name, group token (groupiron.men "
             "group settings), and player RSN, then create "
             "gim_credentials.json at the project root (see SETUP.md step 3). "
             "Env vars GIM_GROUP / GIM_TOKEN / GIM_PLAYER also work.")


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
