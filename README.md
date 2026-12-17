# foodDemo

A restaurant-finding chat assistant, built from four services:

```
web-client (React, :5173)
   │  POST /api/v1/auth/login, /api/v1/chat/stream (SSE)
   ▼
api-gateway (FastAPI, :8000)      accounts, saved chats, daily limits (SQLite)
   │  POST /agent/chat/stream (SSE)
   ▼
agents (LangGraph + OpenAI, :8001)   intent routing, search agent, session memory
   │  MCP over streamable HTTP
   ▼
MCP server (Go, :8080/mcp)        osm_restaurant_search → OpenStreetMap (free, always on)
                                  google_places_search → Google Places (only with a Google key)
```

| Folder | What it is |
|---|---|
| `MCP/` | Go MCP server: restaurant search via OpenStreetMap (free) or Google Places |
| `AI Agent/agents/` | LangGraph agent service |
| `AI Agent/api-gateway/` | FastAPI gateway in front of the agent |
| `AI Agent/web-client/` | React + Vite web app |

## Running it locally

You need Go 1.21+, Python 3.11+, Node 20+ and a model for the agent: Claude,
a free local model through Ollama, or OpenAI (see below). A Google Places API
key is optional: without
one, restaurant search uses OpenStreetMap, which is free but has no ratings or
prices. Start each service in its own terminal.

**1. MCP server**

```bash
cd MCP
go run . mcp --transport http --port 8080
```

To add Google Places search, start it with `GOOGLE_API_KEY=your-key` in front
of `go run`.

**2. Agent**

```bash
cd "AI Agent/agents"
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Then choose the model with `LLM_PROVIDER`, either in `.env` or in front of the
start command:

| Provider | Setup | Start |
|---|---|---|
| **Claude** | A [Claude Console](https://platform.claude.com) account with credit (billed separately from a claude.ai subscription). Sign in with `ant auth login`, or set `ANTHROPIC_API_KEY`. | `LLM_PROVIDER=anthropic uvicorn app.main:app --port 8001` |
| **Ollama** (free, local) | Install [Ollama](https://ollama.com), keep it running, and `ollama pull qwen2.5`. | `LLM_PROVIDER=ollama uvicorn app.main:app --port 8001` |
| **OpenAI** | Set `OPENAI_API_KEY`. | `uvicorn app.main:app --port 8001` |

Claude uses Claude Opus 5.5 at `medium` effort by default; change it with
`ANTHROPIC_MODEL` (for example `claude-haiku-5-5`, the cheapest) and
`ANTHROPIC_EFFORT` (`low` to `max`). Requests Claude declines on safety grounds
are retried on another model automatically (server-side fallbacks). Local
models are slower and less reliable at choosing and calling tools.

**3. API gateway**

```bash
cd "AI Agent/api-gateway"
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # set JWT_SECRET (see the note below)
uvicorn app.main:app --port 8000
```

**4. Web client**

```bash
cd "AI Agent/web-client"
npm install
npm run dev
```

Open http://localhost:5173, choose **Create account**, and sign up with your
name, email and a password of at least 8 characters.

| Page | What it does |
|---|---|
| **Home** | Ask a question, try a suggestion, browse by cuisine, reopen recent chats |
| **Chat** | Talk to the assistant; results appear as restaurant cards |
| **Explore** | Browse restaurants by place, cuisine and type (no AI, so it's fast) |
| **Inbox** | Your saved conversations; open one to continue it, or delete it |

## Running with Docker (any Linux server)

Everything runs in containers: the website (served by Caddy, which also routes
`/api` to the gateway and gets HTTPS certificates automatically), the gateway,
the agent and the MCP server.

On a Linux server with Docker and the compose plugin:

```bash
git clone https://github.com/sammyseb/foodDemo.git && cd foodDemo
cp .env.example .env    # set JWT_SECRET, the AI provider and its key
scripts/deploy.sh       # build, start and health-check
```

For a public site, point a domain's DNS at the server, set `SITE_ADDRESS` in
`.env` to that domain, and open ports 80 and 443; Caddy then serves it over
HTTPS. Later updates: `scripts/deploy.sh --pull`. Accounts and saved chats are
kept in a Docker volume across redeploys.

| Script | What it does |
|---|---|
| `scripts/deploy.sh` | Checks `.env`, builds the images, starts everything and waits until it's healthy |
| `scripts/build.sh [--test]` | Builds the images (after running all tests with `--test`) |
| `scripts/test.sh` | Runs every test suite with the local toolchains |
| `scripts/eval.sh` | Runs the agent evals inside the running agent container |

To use a local model in Docker instead of a hosted one, set
`LLM_PROVIDER=ollama`; the deploy script then starts an Ollama container and
downloads the model.

## Tests

```bash
cd MCP && go test ./...
```

```bash
cd "AI Agent/agents" && pytest
```

```bash
cd "AI Agent/api-gateway" && pytest
```

```bash
cd "AI Agent/web-client" && npx vitest run && npm run build
```

To measure answer quality with a real model (tool selection, relevance,
latency) on 120 labelled questions, see
[`AI Agent/agents/evals`](AI%20Agent/agents/evals/README.md).

None of the tests need API keys: the Python tests use a scripted model and a
fake agent, and the Go tests use stand-in Places and OpenStreetMap APIs.

## Notes

- Accounts, saved chats and daily usage are stored by the gateway in a SQLite
  file (`DATABASE_PATH`, default `AI Agent/api-gateway/data/gateway.db`).
  Passwords are stored as salted scrypt hashes.
- Set `JWT_SECRET` to a long random value before anyone else uses the app
  (the gateway warns while it's the default), e.g.
  `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.
- Each account can send `DAILY_MESSAGE_LIMIT` chat messages a day (default
  50), since each one spends AI credit. Explore searches don't count.
- Conversation history is kept in the agent's memory, per session, and is lost
  when the agent restarts.
- The free search uses OpenStreetMap's Nominatim service, which allows at most
  one request per second (each search makes two or three). For anything beyond
  light use, set `OSM_USER_AGENT` to identify your app with contact details, or
  run your own Nominatim.
- `GOOGLE_PLACES_API_URL` and `OSM_NOMINATIM_URL` point the MCP server at other
  API URLs (used by tests; leave them unset normally).
- Saved chats (the **Inbox**) are stored on the server per account (the 50
  most recent), so they follow you to any browser; logging out removes the
  browser's copy. The assistant's own memory of a conversation is lost when the agent
  restarts, so a reopened old chat keeps its messages but the assistant starts
  without their context.
- Restaurant cards show Google photos, ratings and prices only when the MCP
  server has a Google key; each photo lookup is a billed Places request.
  Without one, cards show an OpenStreetMap map preview instead.
