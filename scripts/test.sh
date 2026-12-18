#!/usr/bin/env bash
# Run every test suite: Go MCP server, agent, gateway and web client.
# Uses the local toolchains (Go, Python with each service installed, Node).
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

step "MCP server (Go)"
(cd MCP && go vet ./... && go test ./...)

step "Agent (Python)"
(cd "AI Agent/agents" && python -m pytest -q)

step "API gateway (Python)"
(cd "AI Agent/api-gateway" && python -m pytest -q)

step "Web client (TypeScript)"
(cd "AI Agent/web-client" && npx vitest run && npm run build)

step "All tests passed"
