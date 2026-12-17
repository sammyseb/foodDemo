# Agent evals

Measures how well the agent handles restaurant questions, so prompt and
routing changes can be judged by numbers and regressions caught before a
release.

## What it runs

`dataset.jsonl` has 120 labelled questions:

| Category | Count | Expected behaviour |
|---|---|---|
| `cuisine_city` | 55 | Search with the city and cuisine (varied wording and typos) |
| `city_only` | 15 | Search the city |
| `neighbourhood` | 10 | Search the neighbourhood |
| `chat` | 25 | No search (greetings, off-topic, food trivia) |
| `no_location` | 15 | No search; ask where |

Each question goes through the real agent graph, with the model chosen by
`LLM_PROVIDER` and the MCP server at `MCP_SERVER_URL`.

## Metrics

All scoring is plain code in `scoring.py` (no model judge), so results are
repeatable.

| Metric | Meaning |
|---|---|
| Tool-selection accuracy | The **model itself** called a search tool when it should and not otherwise. Searches the safeguard had to run count as misses. |
| Intent routing accuracy | Restaurant requests went to the search agent; everything else to chat. |
| Tool-argument accuracy | The model's search used the expected place and cuisine (small typos and synonyms allowed). |
| Search success | A search request ended with restaurants (with the safeguard). |
| Answer relevance | Results match the cuisine and city and the reply names no places that weren't found; for chat, no results; for missing places, the reply asks where. |
| Grounded answers | The reply highlights no restaurant that the search didn't return. |
| Latency p50 / p95, error rate, safeguard searches | As named. |

## Running

Start the MCP server and the model first (e.g. Ollama), then from `AI Agent/agents`:

```bash
python -m evals.run --limit 10            # quick check
python -m evals.run --label baseline --save-baseline
python -m evals.run --label my-change --baseline evals/baseline.json
```

Reports are written to `evals/results/<label>.json` and `.md`, with a list of
missed questions. With `--baseline`, the run exits with status 1 if a quality
metric fell by more than 5 points, errors rose by more than 5 points, or p95
latency rose by more than 25%.

Each question makes one or two OpenStreetMap lookups (limited to one per
second), so a full run takes a few minutes plus the model's time. With a hosted
model, a full run costs a little: each question is two or three model calls.
