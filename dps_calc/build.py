#!/usr/bin/env python3
"""Bundle the DPS sidecar into a single self-contained .mjs (game data included).

Cross-platform port of ``build.sh`` — no bash, Nix, or coreutils required, so it
runs natively on Windows as well as Linux/macOS. esbuild is resolved from the
vendored calc's ``node_modules`` first, then PATH, then ``npx esbuild`` as a last
resort.

Requires ``vendor/osrs-dps-calc`` with ``node_modules`` installed (see SETUP.md).

    python dps_calc/build.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor" / "osrs-dps-calc"
SRC = VENDOR / "src"
NODE_MODULES = VENDOR / "node_modules"
ENTRY = ROOT / "dps_calc" / "sidecar.mts"
OUT = ROOT / "dps_calc" / "sidecar.bundle.mjs"
CALC_REV = "c3831b09b78a24a639d04a1a45f484eaad810d00"

# Same flags as build.sh; paths absolute so cwd/quoting is irrelevant.
ESBUILD_ARGS = [
    str(ENTRY),
    "--bundle",
    "--platform=node",
    "--format=esm",
    "--target=node18",
    f"--outfile={OUT}",
    f"--alias:@={SRC}",
    "--loader:.png=empty",
    "--loader:.css=empty",
    "--log-limit=10",
]


def _esbuild_command() -> list[str]:
    """Resolve how to invoke esbuild, preferring the vendored binary."""
    local = NODE_MODULES / ".bin" / ("esbuild.cmd" if os.name == "nt" else "esbuild")
    if local.exists():
        return [str(local)]
    on_path = shutil.which("esbuild")
    if on_path:
        return [on_path]
    npx = shutil.which("npx")
    if npx:
        # --yes: fetch esbuild on demand if it isn't cached, without prompting.
        return [npx, "--yes", "esbuild"]
    sys.exit(
        "esbuild not found. Install it (npm i -g esbuild), ensure npx is on PATH, "
        "or enter the Nix dev shell (which provides esbuild)."
    )


def _run(cmd: list[str], env: dict) -> None:
    # Windows can't CreateProcess a .cmd/.bat shim (npx.cmd, esbuild.cmd)
    # directly — route those through the command interpreter.
    if os.name == "nt" and cmd[0].lower().endswith((".cmd", ".bat")):
        cmd = [os.environ.get("COMSPEC", "cmd.exe"), "/c", *cmd]
    subprocess.run(cmd, cwd=str(ROOT), env=env, check=True)


def main() -> int:
    if not VENDOR.exists():
        sys.exit(
            f"{VENDOR} not found. Vendor the calc first:\n"
            "  git clone https://github.com/weirdgloop/osrs-dps-calc vendor/osrs-dps-calc\n"
            f"  cd vendor/osrs-dps-calc && git checkout {CALC_REV} && yarn install"
        )
    env = {**os.environ, "NODE_PATH": str(NODE_MODULES)}
    _run(_esbuild_command() + ESBUILD_ARGS, env)
    size_kb = OUT.stat().st_size / 1024
    print(f"Built {OUT.relative_to(ROOT).as_posix()} ({size_kb:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
