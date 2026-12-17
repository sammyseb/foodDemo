# foodDemo

A restaurant-finding chat assistant, built from four services:

```
web-client (React, :5173)
   │  POST /api/v1/auth/login, /api/v1/chat/stream (SSE)
   ▼
api-gateway (FastAPI, :8000)      demo login (JWT), rate limiting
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

You need Go 1.21+, Python 3.11+, Node 20+ and an OpenAI API key (or a local
model through Ollama; see below). A Google Places API key is optional: without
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
cp .env.example .env   # then set OPENAI_API_KEY
uvicorn app.main:app --port 8001
```

To use a free local model instead of OpenAI, install [Ollama](https://ollama.com),
run `ollama pull qwen2.5`, and start the agent with:

```bash
OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_API_KEY=ollama OPENAI_MODEL=qwen2.5 uvicorn app.main:app --port 8001
```

Local models are slower and less reliable at choosing and calling tools.

**3. API gateway**

```bash
cd "AI Agent/api-gateway"
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # set JWT_SECRET; DEMO_PASSWORD defaults to "demo"
uvicorn app.main:app --port 8000
```

**4. Web client**

```bash
cd "AI Agent/web-client"
npm install
npm run dev
```

Open http://localhost:5173 and sign in with any email and the demo password
(`demo` unless you changed `DEMO_PASSWORD`).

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

None of the tests need API keys: the Python tests use a scripted model and a
fake agent, and the Go tests use stand-in Places and OpenStreetMap APIs.

## Notes

- The login is a demo: any email signs in with `DEMO_PASSWORD`. Replace it
  with a real user store before exposing the gateway anywhere public.
- Conversation history is kept in the agent's memory, per session, and is lost
  when the agent restarts.
- OpenStreetMap's Nominatim and Overpass services are free public services
  with usage policies (Nominatim allows at most one request per second). For
  anything beyond light use, set `OSM_USER_AGENT` to identify your app with
  contact details, or run your own instances.
- `GOOGLE_PLACES_API_URL`, `OSM_NOMINATIM_URL` and `OSM_OVERPASS_URL` point the
  MCP server at other API URLs (used by tests; leave them unset normally).
- The web client's **Search** page still shows built-in sample data; only the
  **Chat** page talks to the backend.
