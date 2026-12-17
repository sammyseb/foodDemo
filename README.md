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
MCP server (Go, :8080/mcp)        google_places_search tool → Google Places API
```

| Folder | What it is |
|---|---|
| `MCP/` | Go MCP server exposing Google Places search |
| `AI Agent/agents/` | LangGraph agent service |
| `AI Agent/api-gateway/` | FastAPI gateway in front of the agent |
| `AI Agent/web-client/` | React + Vite web app |

## Running it locally

You need Go 1.21+, Python 3.11+, Node 20+, a Google Places API key and an
OpenAI API key. Start each service in its own terminal.

**1. MCP server**

```bash
cd MCP
export GOOGLE_API_KEY=your-google-places-key
go run . mcp --transport http --port 8080
```

**2. Agent**

```bash
cd "AI Agent/agents"
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # then set OPENAI_API_KEY
uvicorn app.main:app --port 8001
```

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
fake agent, and the Go tests use a stand-in Places API.

## Notes

- The login is a demo: any email signs in with `DEMO_PASSWORD`. Replace it
  with a real user store before exposing the gateway anywhere public.
- Conversation history is kept in the agent's memory, per session, and is lost
  when the agent restarts.
- `GOOGLE_PLACES_API_URL` points the MCP server at a different Places API base
  URL (used by tests; leave it unset normally).
- The web client's **Search** page still shows built-in sample data; only the
  **Chat** page talks to the backend.
