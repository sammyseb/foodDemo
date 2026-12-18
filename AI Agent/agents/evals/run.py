"""
Run the agent evals.

Each question in evals/dataset.jsonl goes through the real agent graph, with
the model chosen by LLM_PROVIDER and the MCP server at MCP_SERVER_URL, so
start those first. Results are scored by evals/scoring.py.

    python -m evals.run                      # all 120 questions
    python -m evals.run --limit 10           # a quick check
    python -m evals.run --label tuned-prompt --baseline evals/baseline.json
    python -m evals.run --save-baseline      # make this run the baseline

Exits with status 1 when --baseline is given and a metric regressed, so it can
gate a release.
"""

import argparse
import asyncio
import json
import shutil
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import get_settings
from app.constants import INTENT_MAPPING
from app.errors import describe_error
from evals.scoring import find_regressions, summarize
from graph.builder import create_agent_graph, create_turn_input, session_config

EVALS_DIR = Path(__file__).resolve().parent
DATASET = EVALS_DIR / "dataset.jsonl"
RESULTS_DIR = EVALS_DIR / "results"
BASELINE = EVALS_DIR / "baseline.json"


def load_dataset(path: Path = DATASET, categories: Optional[list[str]] = None) -> list[dict]:
    cases = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if categories:
        cases = [c for c in cases if c["category"] in categories]
    return cases


async def run_case(graph, case: dict) -> dict[str, Any]:
    """Send one question through the agent and record what happened."""
    started = time.perf_counter()
    try:
        state = await graph.ainvoke(create_turn_input(case["query"]), session_config(f"eval-{uuid.uuid4()}"))
        error = state.get("error")
    except Exception as e:  # recorded and scored as an error, not a crash
        state, error = {}, describe_error(e)
    trace = state.get("search_trace") or {}
    intent = state.get("intent")
    return {
        "id": case["id"],
        "intent": intent,
        "route": "search" if INTENT_MAPPING.get(intent or "chat") == "search_agent" else "chat",
        "entities": state.get("entities") or {},
        "searched_by": trace.get("searched_by"),
        "model_tool_calls": trace.get("model_tool_calls", []),
        "model_answer": trace.get("model_answer", ""),
        "restaurants": [
            {k: r.get(k) for k in ("name", "address", "cuisine")} for r in state.get("restaurants") or []
        ],
        "response": state.get("final_response", ""),
        "latency_s": round(time.perf_counter() - started, 3),
        "error": error,
    }


async def run_all(graph, cases: list[dict], concurrency: int = 1, progress: bool = True) -> list[dict]:
    semaphore = asyncio.Semaphore(concurrency)
    results: list[Optional[dict]] = [None] * len(cases)
    done = 0

    async def worker(i: int, case: dict):
        nonlocal done
        async with semaphore:
            results[i] = await run_case(graph, case)
        done += 1
        if progress:
            r = results[i]
            mark = "ERR" if r["error"] else ("tool" if r["model_tool_calls"] else "----")
            print(f"[{done:3}/{len(cases)}] {mark} {r['latency_s']:6.1f}s  {case['id']:<18} {case['query'][:60]}", flush=True)

    await asyncio.gather(*(worker(i, c) for i, c in enumerate(cases)))
    return [r for r in results if r is not None]


def _pct(value: Optional[float]) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def markdown_report(report: dict) -> str:
    o = report["summary"]["overall"]
    lines = [
        f"# Agent eval: {report['label']}",
        "",
        f"{report['started_at']} · provider `{report['provider']}` · model `{report['model']}` · {o['cases']} questions",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Tool-selection accuracy (model's own choice) | {_pct(o['tool_selection_accuracy'])} |",
        f"| Intent routing accuracy | {_pct(o['intent_accuracy'])} |",
        f"| Tool-argument accuracy (place and cuisine) | {_pct(o['tool_args_accuracy'])} |",
        f"| Search success (with safeguard) | {_pct(o['search_success_rate'])} |",
        f"| Answer relevance | {_pct(o['answer_relevance'])} |",
        f"| Grounded answers (no invented places) | {_pct(o['grounded_rate'])} |",
        f"| Error rate | {_pct(o['error_rate'])} |",
        f"| Safeguard searches (model skipped the tool) | {o['safeguard_rescues']} |",
        f"| Latency p50 / p95 | {o['latency_p50_s']}s / {o['latency_p95_s']}s |",
        "",
        "## By category",
        "",
        "| Category | Cases | Tool selection | Intent | Tool args | Relevance |",
        "|---|---|---|---|---|---|",
    ]
    for cat, m in report["summary"]["by_category"].items():
        lines.append(
            f"| {cat} | {m['cases']} | {_pct(m['tool_selection_accuracy'])} | {_pct(m['intent_accuracy'])} "
            f"| {_pct(m['tool_args_accuracy'])} | {_pct(m['answer_relevance'])} |"
        )
    misses = [
        (c, r, s)
        for c, r, s in zip(report["cases"], report["results"], report["summary"]["per_case"], strict=True)
        if s["tool_selection"] == 0 or s["intent"] == 0 or s["tool_args"] == 0
    ]
    if misses:
        lines += [
            "", "## Misses", "",
            "| Case | Question | Route | Model tool calls | Model's own reply |", "|---|---|---|---|---|",
        ]
        for c, r, _ in misses[:40]:
            calls = "; ".join(f"{t['name']}({json.dumps(t['args'])})" for t in r["model_tool_calls"]) or "none"
            answer = " ".join((r.get("model_answer") or "").split())[:120]
            lines.append(
                f"| {c['id']} | {c['query']} | {r['route']} | {calls.replace('|', '/')} | {answer.replace('|', '/')} |"
            )
    if report.get("regressions") is not None:
        lines += ["", "## Compared with baseline", ""]
        lines += [f"- ❌ {p}" for p in report["regressions"]] or ["- ✅ No regressions"]
    return "\n".join(lines) + "\n"


def model_name(settings) -> str:
    provider = settings.llm_provider.strip().lower()
    return {"anthropic": settings.anthropic_model, "ollama": settings.ollama_model}.get(provider, settings.openai_model)


async def main(argv: Optional[list[str]] = None, factory=None) -> int:
    parser = argparse.ArgumentParser(description="Run the restaurant agent evals.")
    parser.add_argument("--label", default=None, help="Name for this run (default: a timestamp)")
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N questions")
    parser.add_argument(
        "--sample", type=int, default=None,
        help="Run N questions spread evenly over the dataset (covers every category)",
    )
    parser.add_argument("--category", action="append", help="Only these categories (repeatable)")
    parser.add_argument("--concurrency", type=int, default=1, help="Questions in parallel (default 1)")
    parser.add_argument("--baseline", type=Path, default=None, help="Compare with this baseline JSON")
    parser.add_argument("--save-baseline", action="store_true", help=f"Also save this run as {BASELINE.name}")
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)

    settings = get_settings()
    if factory is None:
        from agents.factory import AgentFactory

        factory = AgentFactory(settings)
    graph = create_agent_graph(factory.create_router(), factory.create_search(), factory.llm)

    cases = load_dataset(args.dataset, args.category)
    if args.sample and args.sample < len(cases):
        step = len(cases) / args.sample
        cases = [cases[int(i * step)] for i in range(args.sample)]
    cases = cases[: args.limit]
    started = datetime.now(timezone.utc)
    label = args.label or started.strftime("%Y%m%d-%H%M%S")
    print(f"Running {len(cases)} questions ({settings.llm_provider} / {model_name(settings)})...", flush=True)
    results = await run_all(graph, cases, args.concurrency)

    summary = summarize(cases, results)
    report = {
        "label": label,
        "started_at": started.isoformat(timespec="seconds"),
        "provider": settings.llm_provider,
        "model": model_name(settings),
        "summary": summary,
        "cases": cases,
        "results": results,
        "regressions": None,
    }
    if args.baseline:
        baseline = json.loads(args.baseline.read_text())
        report["regressions"] = find_regressions(summary["overall"], baseline["summary"]["overall"])
        report["baseline_label"] = baseline.get("label")

    args.out.mkdir(parents=True, exist_ok=True)
    json_path = args.out / f"{label}.json"
    json_path.write_text(json.dumps(report, indent=2))
    md = markdown_report(report)
    (args.out / f"{label}.md").write_text(md)
    if args.save_baseline:
        shutil.copyfile(json_path, BASELINE)

    print("\n" + md)
    print(f"Saved {json_path} and {json_path.with_suffix('.md')}" + (f"; baseline -> {BASELINE}" if args.save_baseline else ""))
    return 1 if report["regressions"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
