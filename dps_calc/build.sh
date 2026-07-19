#!/usr/bin/env bash
# Bundle the DPS sidecar into a single self-contained .mjs (game data included).
# Requires: esbuild (via nix-shell), vendor/osrs-dps-calc with node_modules installed.
set -euo pipefail
cd "$(dirname "$0")/.."

nix-shell -p esbuild --run "\
  NODE_PATH=$PWD/vendor/osrs-dps-calc/node_modules \
  esbuild dps_calc/sidecar.mts \
    --bundle \
    --platform=node \
    --format=esm \
    --target=node18 \
    --outfile=dps_calc/sidecar.bundle.mjs \
    --alias:@=$PWD/vendor/osrs-dps-calc/src \
    --loader:.png=empty \
    --loader:.css=empty \
    --log-limit=10"

echo "Built dps_calc/sidecar.bundle.mjs ($(du -h dps_calc/sidecar.bundle.mjs | cut -f1))"
