#!/usr/bin/env bash
# Runs the synthetic suite in the test image with no network, as tf's tests/docker/run.sh does.
# Usage: scripts/run.sh [vitest args...]   (SUITE=budget for the budgets)
set -euo pipefail
image=${SHARD_LAB_IMAGE:-shard-lab-tests}
docker run --rm --network none -u "$(id -u):$(id -g)" -e SUITE -v "$PWD:$PWD" -w "$PWD" "$image" \
  bash -euc 'node scripts/gen.mjs; pnpm exec vitest run "$@"' _ "$@"
