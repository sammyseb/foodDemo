#!/usr/bin/env bash
# Run the agent evals inside the running agent container (start the app with
# scripts/deploy.sh first). Reports are written to ./eval-results.
#   scripts/eval.sh --limit 10
#   scripts/eval.sh --label tuned --baseline evals/baseline.json
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p eval-results
MOUNTS=(-v "$PWD/eval-results:/results")
# Share a saved baseline, if there is one (a missing file would become a folder).
BASELINE="$PWD/AI Agent/agents/evals/baseline.json"
[[ -f "$BASELINE" ]] && MOUNTS+=(-v "$BASELINE:/app/evals/baseline.json")
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" "${MOUNTS[@]}" \
  agent python -m evals.run --out /results "$@"
