#!/usr/bin/env bash
# Bundle the DPS sidecar. Thin wrapper around the cross-platform builder
# (dps_calc/build.py) — kept so existing docs/commands that reference build.sh
# keep working. On a Nix host without esbuild already on PATH, pull it from Nix
# for the build; otherwise build.py resolves esbuild itself (node_modules/npx).
set -euo pipefail
cd "$(dirname "$0")/.."

if command -v nix-shell >/dev/null 2>&1 && ! command -v esbuild >/dev/null 2>&1; then
  exec nix-shell -p esbuild --run "python3 dps_calc/build.py"
fi
exec python3 dps_calc/build.py
