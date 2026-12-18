# foodDemo

A restaurant-finding chat assistant. Ask "Italian food in Seattle?" and an AI
agent searches real restaurant data and answers with cards you can act on
(directions, website, phone, hours). It also has a fast browsing page, saved
chats, accounts, an evaluation suite that measures the agent's quality, and a
Docker setup for running it on a server.

## How it works

### The big picture

Four services work together. Each one has a single job:

```mermaid
flowchart TB
    U(["👤 You, in a browser"])

    subgraph WEB["1 · Website — React"]
        UI["Pages: Home · Chat · Explore · Inbox<br/>Restaurant cards"]
    end

    subgraph GW["2 · API gateway — FastAPI"]
        AUTH["Accounts & sign-in (JWT)"]
        LIM["Daily message limit"]
        SAVE["Saved chats"]
        DB[("SQLite<br/>users · chats · usage")]
    end

    subgraph AG["3 · Agent — LangGraph"]
        ROUTER["Router<br/>what does the user want?"]
        SEARCH["Search agent<br/>calls tools, writes the answer"]
        CHAT["Chat reply<br/>no tools"]
        MEM[("Conversation memory")]
    end

    subgraph MCPS["4 · MCP server — Go"]
        OSM["osm_restaurant_search<br/>free, always on"]
        GOO["google_places_search<br/>only with a Google key"]
    end

    LLM{{"AI model<br/>Claude · OpenAI · Ollama"}}
    NOM[("OpenStreetMap<br/>Nominatim")]
    GPL[("Google Places")]

    U <--> UI
    UI -- "HTTPS + streaming (SSE)" --> GW
    GW -- "HTTP + streaming (SSE)" --> AG
    AG <-- "prompts / replies" --> LLM
    AG -- "MCP tool calls" --> MCPS
    OSM --> NOM
    GOO --> GPL
    AUTH --- DB
    SAVE --- DB
    LIM --- DB
    ROUTER --> SEARCH
    ROUTER --> CHAT
```

| # | Service | Job | Talks to |
|---|---|---|---|
| 1 | **Website** (`AI Agent/web-client`) | Everything you see: sign-in, chat, cards, browsing, saved chats | The gateway only |
| 2 | **API gateway** (`AI Agent/api-gateway`) | The front door: checks who you are, enforces limits, stores accounts and saved chats | The agent |
| 3 | **Agent** (`AI Agent/agents`) | The brain: understands the question, decides whether to search, writes the answer | The AI model and the MCP server |
| 4 | **MCP server** (`MCP`) | The hands: actually looks up restaurants | OpenStreetMap or Google |

A simple way to remember it: **the website shows, the gateway guards, the agent
thinks, the MCP server fetches.** The AI model never touches restaurant data
directly, and the website never talks to the AI directly.

### The life of one chat message

What happens when you type *"Italian food in Seattle?"* and press Enter:

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant Web as Website
    participant GW as API gateway
    participant Agent
    participant LLM as AI model
    participant MCP as MCP server
    participant OSM as OpenStreetMap

    You->>Web: "Italian food in Seattle?"
    Web->>GW: POST /api/v1/chat/stream + sign-in token
    GW->>GW: Check token · count 1 of today's 50 messages
    GW-->>Web: event: session_id
    GW->>Agent: POST /agent/chat/stream (session = your id + chat id)
    Note over Web,Agent: Every event from the agent passes through the gateway on its way to the website
    Agent->>LLM: Router: what does the user want?
    LLM-->>Agent: {"intent": "search", "location": "Seattle", "cuisine": "italian"}
    Agent-->>Web: event: intent
    Agent->>LLM: Search agent: question + the search tool
    LLM-->>Agent: call osm_restaurant_search(location="Seattle", cuisine="italian")
    Agent->>MCP: MCP tools/call
    MCP->>OSM: look up "Seattle", then nearby Italian places
    OSM-->>MCP: places with addresses, hours, websites
    MCP-->>Agent: text for the model + structured restaurant data
    Agent-->>Web: event: restaurants (the cards appear)
    Agent->>LLM: here are the results — write a short reply
    LLM-->>Agent: "I found some great Italian spots..."
    Agent-->>Web: event: content (the reply appears)
    Agent-->>Web: [DONE]
    Web->>GW: PUT /api/v1/conversations/{id} (save the chat)
```

Step by step:

1. **The website** sends your message with your sign-in token and the
   conversation's ID, and starts listening to a **stream** (Server-Sent Events),
   so pieces of the answer appear as soon as they're ready.
2. **The gateway** checks the token, counts the message against your daily
   limit (each message spends AI credit), and forwards it to the agent. It
   prefixes the session ID with your account ID, so nobody can read another
   person's conversation.
3. **The agent's router** asks the AI model to classify the message (search,
   chat, details...) and pull out the place and cuisine. A keyword backup
   catches food questions the model mislabels.
4. **The search agent** gives the model the search tool. The model decides to
   call it, with the place and cuisine as arguments.
5. **The MCP server** runs the search (OpenStreetMap, or Google when a key is
   set) and returns two things: readable text for the model, and **structured
   data** (name, address, coordinates, hours, phone, website, rating, photo)
   for the cards.
6. **The cards** are streamed to the website straight away; then the model
   writes a short reply based **only** on those results.
7. When the reply is done, **the website saves the conversation** to your
   account, so it appears in the Inbox on any browser.

**Browsing (the Explore page) skips the AI entirely:** website → gateway
`/api/v1/search` → agent `/agent/search` → MCP tool → results. That's why it
answers in seconds even with a slow local model.

### How the agent decides

The agent is a small **LangGraph** state machine. Every message runs through
the same graph:

```mermaid
flowchart TD
    START(["New message"]) --> R["<b>classify_intent</b><br/>AI model returns intent + place + cuisine<br/>(keyword backup if it fails)"]
    R -->|"search · details · recommend · reserve<br/>or any food question"| S
    R -->|"chat: greetings, thanks, off-topic"| C["<b>generate_response</b><br/>friendly reply, never names restaurants"]

    subgraph S["<b>search_agent</b>"]
        direction TB
        S1["AI model + search tool<br/>(tool-calling loop)"] --> Q{"Did the model<br/>call the tool?"}
        Q -->|yes| A["Use its answer and results"]
        Q -->|"no, and we know the place"| SG["🛡️ <b>Safeguard</b>: run the search directly,<br/>then have the model summarize ONLY those results"]
        Q -->|"no, and no place given"| ASK["Ask: where would you like to eat?"]
    end

    A --> END(["Reply + restaurant cards"])
    SG --> END
    ASK --> END
    C --> END

    MEM[("Memory per conversation<br/>(checkpointer, keyed by session ID)")] -.-> R
```

- **Why a router?** Small talk doesn't need a search (or its cost and delay).
  Only the search path can look restaurants up.
- **Why the safeguard?** Language models sometimes answer from memory instead
  of searching, and invent restaurants with fake addresses and ratings. The
  safeguard guarantees every restaurant shown came from a real search. It also
  records that the model skipped the tool, so the evals can measure it.
- **Memory:** each conversation's messages are kept (in memory) under its
  session ID, so follow-ups like "which one is cheapest?" have context.
- **Model choice:** `LLM_PROVIDER` picks Claude, OpenAI or a local Ollama
  model; nothing else changes.

### Why MCP?

**MCP (Model Context Protocol)** is a standard way for a tool server to
describe its tools, so any AI app can use them. When the agent starts, it asks
the MCP server *"what tools do you have?"* and gets back each tool's name,
description and arguments. That means:

- **Swap the brain** without touching the tools: Claude, OpenAI and Ollama all
  use the same MCP server.
- **Add tools** without touching the agent: with a Google key the server also
  offers `google_places_search`, and the agent picks it up automatically.

The MCP server is written in **Go** (fast, one small binary). It respects
OpenStreetMap's rules (at most one request per second, an identifying app
name, attribution) and never sends the Google key to browsers: it turns
Google photos into short-lived key-free links.

### Where data lives

```mermaid
erDiagram
    USERS ||--o{ CONVERSATIONS : "saves (50 most recent)"
    USERS ||--o{ USAGE : "counts messages per day"
    USERS {
        text id PK
        text email UK "lower-case"
        text name
        text password_hash "salted scrypt, never the password"
        text created_at
    }
    CONVERSATIONS {
        text id PK "also the agent session ID"
        text user_id PK, FK
        text title
        json messages "text + restaurant cards"
        text created_at
        text updated_at
    }
    USAGE {
        text user_id PK, FK
        text day PK "UTC date"
        int count "chat messages sent"
    }
```

| Data | Where | Lasts |
|---|---|---|
| Accounts, saved chats, daily usage | Gateway's **SQLite** file (`DATABASE_PATH`; a Docker volume in production) | Permanently |
| What the assistant remembers mid-conversation | Agent's **in-memory checkpointer** | Until the agent restarts |
| Your sign-in token and a copy of your chats | **Browser** storage | Until you log out |
| Restaurant data | Fetched live from OpenStreetMap / Google | Not stored |

**Security in short:** passwords are stored only as salted scrypt hashes;
sign-in answers the same for wrong emails and wrong passwords; tokens are
signed with `JWT_SECRET` and must belong to an existing account; every
saved-chat query is filtered by your account; sign-in, sign-up, chat and search
are rate limited; the website, links and photos never carry API keys.

### Measuring quality: the evals

`AI Agent/agents/evals` runs **120 labelled questions** through the real agent
and scores what it did, in plain code (no AI judge), so scores are repeatable:

```mermaid
flowchart LR
    D[("120 labelled questions<br/>5 categories")] --> RUN["Run each through<br/>the real agent"]
    RUN --> T["Record: route, model's own tool calls,<br/>arguments, results, reply, time"]
    T --> SC["Score: tool selection · routing · arguments ·<br/>search success · relevance · grounding · latency"]
    SC --> REP["Report (JSON + Markdown)<br/>with every miss"]
    REP --> CMP{"Compare with<br/>baseline"}
    CMP -->|"worse by > 5 points"| FAIL["❌ exit 1 (block the release)"]
    CMP -->|"same or better"| OK["✅ pass"]
```

The key metric, **tool-selection accuracy**, measures the model's **own**
choice, before the safeguard steps in, so the safeguard can't hide mistakes.
See [`AI Agent/agents/evals/README.md`](AI%20Agent/agents/evals/README.md).

### Running in production

```mermaid
flowchart LR
    I(["Internet"]) -- "HTTPS :443" --> CADDY
    subgraph HOST["Linux server — docker compose"]
        CADDY["<b>web</b> · Caddy<br/>serves the website<br/>auto HTTPS certificates"]
        CADDY -- "/api/*" --> GWC["<b>gateway</b><br/>+ volume: SQLite"]
        GWC --> AGC["<b>agent</b>"]
        AGC --> MCPC["<b>mcp</b><br/>(distroless image)"]
        AGC -.-> OLL["<b>ollama</b><br/>(optional profile)"]
    end
    AGC -- "API" --> LLMS{{"Claude / OpenAI"}}
    MCPC --> EXT[("OpenStreetMap / Google")]
```

Only the `web` container is reachable from outside; the others talk on a
private Docker network. `scripts/deploy.sh` checks your settings, builds the
images, starts everything and waits for the health checks.

### Where things are in the code

| Area | Path |
|---|---|
| Pages and navigation | `AI Agent/web-client/src/pages/`, `src/App.tsx` |
| Chat (sending, streaming, saving) | `AI Agent/web-client/src/features/chat/` |
| Restaurant cards | `AI Agent/web-client/src/features/restaurant/` |
| Gateway routes (auth, chat, search, conversations) | `AI Agent/api-gateway/routers/` |
| Database and password hashing | `AI Agent/api-gateway/db/` |
| Daily limit | `AI Agent/api-gateway/dependencies/quota.py` |
| Agent graph (router → search / chat) | `AI Agent/agents/graph/` |
| Router, search agent, safeguard | `AI Agent/agents/agents/` |
| Choosing Claude / OpenAI / Ollama | `AI Agent/agents/agents/factory.py` |
| Loading tools from the MCP server | `AI Agent/agents/tools/factory.py` |
| Evals | `AI Agent/agents/evals/` |
| MCP tools (OpenStreetMap, Google) | `MCP/internal/osm.go`, `MCP/internal/mcp_server.go`, `MCP/internal/restaurant.go` |
| Docker and scripts | `docker-compose.yml`, `*/Dockerfile`, `AI Agent/web-client/Caddyfile`, `scripts/` |

### Ports and endpoints

| Service | Local port | Main endpoints |
|---|---|---|
| Website (dev) | 5173 | `/`, `/chat/:id`, `/explore`, `/inbox`, `/login` |
| Gateway | 8000 | `POST /api/v1/auth/register` · `login` · `GET /auth/me` · `POST /chat/stream` · `POST /search` · `GET/PUT/DELETE /conversations` · `GET /health` |
| Agent | 8001 | `POST /agent/chat/stream` · `POST /agent/chat` · `POST /agent/search` · `GET /health` |
| MCP server | 8080 | `/mcp` (MCP over streamable HTTP) |
| Ollama (optional) | 11434 | `/v1` (OpenAI-compatible) |

The stream sends these events, in order: `session_id`, `intent`, `actions`
(raw tool output), `restaurants` (the cards), `content` (the reply), or
`error`, and finally `[DONE]`.

| Folder | What it is |
|---|---|
| `MCP/` | Go MCP server: restaurant search via OpenStreetMap (free) or Google Places |
| `AI Agent/agents/` | LangGraph agent service, with the evals |
| `AI Agent/api-gateway/` | FastAPI gateway: accounts, limits, saved chats |
| `AI Agent/web-client/` | React + Vite web app |
| `scripts/` | Test, build, deploy and eval scripts |

The `Architecture.md` and `Implementation-Plan.md` files inside each service
folder are the original design notes and are out of date; this README
describes the system as it is.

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
