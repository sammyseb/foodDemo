#!/usr/bin/env bash
# Build and (re)start the app with Docker Compose on this Linux host, then
# check that it's healthy.
#
#   scripts/deploy.sh           deploy the current checkout
#   scripts/deploy.sh --pull    git pull first (fast-forward only)
#
# Needs Docker with the compose plugin, and a filled-in .env (see .env.example).
set -euo pipefail
cd "$(dirname "$0")/.."

say()  { printf '\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

command -v docker >/dev/null || fail "Docker is not installed."
docker compose version >/dev/null 2>&1 || fail "The Docker compose plugin is not installed."
[[ -f .env ]] || fail "No .env file. Copy .env.example to .env and fill it in."

# Read settings the script needs (without exporting the rest of .env).
env_value() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'; }
JWT=$(env_value JWT_SECRET || true)
[[ ${#JWT} -ge 32 ]] || fail "Set JWT_SECRET in .env to a long random value (32+ characters)."
PROVIDER=$(env_value LLM_PROVIDER || true); PROVIDER=${PROVIDER:-anthropic}
HTTP_PORT=$(env_value HTTP_PORT || true); HTTP_PORT=${HTTP_PORT:-80}
if [[ "$PROVIDER" == "anthropic" && -z "$(env_value ANTHROPIC_API_KEY || true)" ]]; then
  fail "LLM_PROVIDER is anthropic but ANTHROPIC_API_KEY is empty in .env."
fi
if [[ "$PROVIDER" == "openai" && -z "$(env_value OPENAI_API_KEY || true)" ]]; then
  fail "LLM_PROVIDER is openai but OPENAI_API_KEY is empty in .env."
fi

if [[ "${1:-}" == "--pull" ]]; then
  say "Updating the code..."
  git pull --ff-only
fi

PROFILE_ARGS=()
[[ "$PROVIDER" == "ollama" ]] && PROFILE_ARGS=(--profile ollama)

say "Building images..."
docker compose "${PROFILE_ARGS[@]}" build

say "Starting services..."
docker compose "${PROFILE_ARGS[@]}" up -d --remove-orphans

if [[ "$PROVIDER" == "ollama" ]]; then
  MODEL=$(env_value OLLAMA_MODEL || true); MODEL=${MODEL:-qwen2.5}
  say "Making sure Ollama has $MODEL (the first download takes a while)..."
  docker compose exec -T ollama ollama pull "$MODEL"
fi

say "Waiting for the app to be healthy..."
for _ in $(seq 1 60); do
  if curl -fsS "http://localhost:${HTTP_PORT}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
curl -fsS "http://localhost:${HTTP_PORT}/health" >/dev/null || {
  docker compose ps
  fail "The app didn't become healthy. See: docker compose logs --tail 50"
}
curl -fsS "http://localhost:${HTTP_PORT}/" | grep -q '<div id="root">' || fail "The website didn't load."

docker compose ps
SITE=$(env_value SITE_ADDRESS || true)
if [[ -n "$SITE" && "$SITE" != :* ]]; then
  say "Deployed: https://$SITE"
else
  say "Deployed: http://localhost:${HTTP_PORT} (set SITE_ADDRESS to a domain for HTTPS)"
fi
