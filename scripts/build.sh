#!/usr/bin/env bash
# Build the Docker images for every service.
#   scripts/build.sh            build
#   scripts/build.sh --test     run all tests first (needs the local toolchains)
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "${1:-}" == "--test" ]]; then
  scripts/test.sh
fi

# JWT_SECRET is only checked when starting; a placeholder lets images build
# before .env exists.
JWT_SECRET="${JWT_SECRET:-build-only}" docker compose build --pull
docker compose images
