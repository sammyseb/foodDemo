"""
Scoring for the agent evals. Every check is plain code (no model judge), so
scores are repeatable and each one can be traced to a rule below.
"""

import re
import statistics
from difflib import SequenceMatcher
from typing import Any, Optional

# Words that count as the same cuisine (results are tagged inconsistently).
CUISINE_SYNONYMS = {
    "mexican": ["mexican", "taco", "tex-mex", "burrito"],
    "barbecue": ["barbecue", "bbq"],
    "steak": ["steak"],
    "burger": ["burger"],
    "sushi": ["sushi", "japanese"],
    "ramen": ["ramen", "japanese", "noodle"],
    "dim sum": ["dim sum", "dim_sum", "chinese", "cantonese"],
    "pizza": ["pizza", "italian"],
    "vegan": ["vegan", "vegetarian"],
    "vegetarian": ["vegetarian", "vegan"],
    "korean": ["korean"],
    "seafood": ["seafood", "fish"],
    "mediterranean": ["mediterranean", "greek", "lebanese", "middle eastern", "turkish"],
}

ASK_WORDS = ("where", "which city", "what city", "location", "neighborhood", "neighbourhood", "area")


def cuisine_words(cuisine: str) -> list[str]:
    return CUISINE_SYNONYMS.get(cuisine, [cuisine])


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", (text or "").lower()).strip()


def fuzzy_contains(haystack: str, needle: str, threshold: float = 0.8) -> bool:
    """True if needle appears in haystack, allowing small typos ("seatle" ~ "seattle")."""
    hay, need = _norm(haystack), _norm(needle)
    if not need:
        return True
    if need in hay:
        return True
    words, n = hay.split(), len(need.split())
    windows = (" ".join(words[i : i + n]) for i in range(max(1, len(words) - n + 1)))
    return any(SequenceMatcher(None, w, need).ratio() >= threshold for w in windows)


def search_calls(case_result: dict) -> list[dict]:
    """The model's tool calls. Every tool the MCP server offers is a restaurant search."""
    return list(case_result.get("model_tool_calls", []))


def args_text(call: dict) -> str:
    args = call.get("args") or {}
    return " ".join(str(args.get(k, "")) for k in ("location", "query", "cuisine"))


def bold_names(response: str) -> list[str]:
    """Names the reply highlights, e.g. **Pasta Place** (how the agent names places)."""
    return [m.strip() for m in re.findall(r"\*\*([^*]+)\*\*", response or "") if m.strip()]


def score_case(case: dict, result: dict) -> dict[str, Optional[float]]:
    """Score one case. A value of None means the check doesn't apply to this case."""
    expect = case["expect"]
    calls = search_calls(result)
    restaurants = result.get("restaurants", [])
    response = result.get("response", "")
    scores: dict[str, Optional[float]] = {}

    # Routing: restaurant requests go to the search agent, the rest to chat.
    scores["intent"] = float((result.get("route") == expect["route"]))

    # Tool selection, by the model itself (before the safeguard steps in).
    scores["tool_selection"] = float(bool(calls) == expect["search"])

    # Tool arguments: the model searched the expected place and cuisine.
    if expect["search"] and calls:
        text = " ".join(args_text(c) for c in calls)
        location_ok = fuzzy_contains(text, expect["location"])
        cuisine_ok = not expect["cuisine"] or any(fuzzy_contains(text, w) for w in cuisine_words(expect["cuisine"]))
        scores["tool_args"] = float(location_ok and cuisine_ok)
    else:
        scores["tool_args"] = None

    # End to end, with the safeguard: a search request found restaurants.
    scores["search_success"] = float(len(restaurants) > 0) if expect["search"] else None

    # Answer relevance.
    checks: list[float] = []
    if expect["search"]:
        names = [r.get("name") or "" for r in restaurants]
        invented = [b for b in bold_names(response) if not any(fuzzy_contains(n, b, 0.85) or fuzzy_contains(b, n, 0.85) for n in names)]
        # Cuisine names and the city may be bold too; they aren't places.
        invented = [b for b in invented if not fuzzy_contains(b, expect["location"] or "\u0000")
                    and not (expect["cuisine"] and any(fuzzy_contains(b, w) for w in cuisine_words(expect["cuisine"])))]
        scores["grounded"] = float(not invented) if restaurants else None
        if restaurants:
            checks.append(scores["grounded"])
            if expect["cuisine"]:
                words = cuisine_words(expect["cuisine"])
                matching = sum(
                    any(fuzzy_contains(" ".join(r.get("cuisine") or []) + " " + (r.get("name") or ""), w) for w in words)
                    for r in restaurants
                )
                checks.append(matching / len(restaurants))
            if case["category"] in ("cuisine_city", "city_only"):
                in_city = sum(fuzzy_contains(r.get("address") or "", expect["location"]) for r in restaurants)
                checks.append(in_city / len(restaurants))
        else:
            checks.append(0.0)
    else:
        scores["grounded"] = None
        checks.append(float(not restaurants and bool(response.strip())))
        if expect["ask_location"]:
            checks.append(float(any(w in response.lower() for w in ASK_WORDS)))
    scores["relevance"] = sum(checks) / len(checks)

    scores["error"] = float(bool(result.get("error")))
    return scores


def _mean(values: list[Optional[float]]) -> Optional[float]:
    present = [v for v in values if v is not None]
    return round(sum(present) / len(present), 4) if present else None


def _percentile(values: list[float], pct: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[index], 3)


def summarize(cases: list[dict], results: list[dict]) -> dict[str, Any]:
    """Aggregate metrics over all cases, overall and per category."""
    scored = [score_case(c, r) for c, r in zip(cases, results, strict=True)]
    latencies = [r["latency_s"] for r in results if r.get("latency_s") is not None]

    def metrics(indices: list[int]) -> dict[str, Any]:
        return {
            "cases": len(indices),
            "tool_selection_accuracy": _mean([scored[i]["tool_selection"] for i in indices]),
            "intent_accuracy": _mean([scored[i]["intent"] for i in indices]),
            "tool_args_accuracy": _mean([scored[i]["tool_args"] for i in indices]),
            "search_success_rate": _mean([scored[i]["search_success"] for i in indices]),
            "answer_relevance": _mean([scored[i]["relevance"] for i in indices]),
            "grounded_rate": _mean([scored[i]["grounded"] for i in indices]),
            "error_rate": _mean([scored[i]["error"] for i in indices]),
        }

    overall = metrics(list(range(len(cases))))
    overall.update(
        {
            "safeguard_rescues": sum(r.get("searched_by") == "safeguard" for r in results),
            "latency_p50_s": _percentile(latencies, 50),
            "latency_p95_s": _percentile(latencies, 95),
            "latency_mean_s": round(statistics.mean(latencies), 3) if latencies else None,
        }
    )
    categories = list(dict.fromkeys(c["category"] for c in cases))
    by_category = {cat: metrics([i for i, c in enumerate(cases) if c["category"] == cat]) for cat in categories}
    return {"overall": overall, "by_category": by_category, "per_case": scored}


# Metrics that must not drop (higher is better) and how much they may move.
QUALITY_METRICS = [
    "tool_selection_accuracy", "intent_accuracy", "tool_args_accuracy",
    "search_success_rate", "answer_relevance", "grounded_rate",
]


def find_regressions(current: dict, baseline: dict, tolerance: float = 0.05, latency_tolerance: float = 0.25) -> list[str]:
    """Compare overall metrics with a baseline run; return a line per regression."""
    problems = []
    for name in QUALITY_METRICS:
        now, before = current.get(name), baseline.get(name)
        if now is not None and before is not None and now < before - tolerance:
            problems.append(f"{name} fell from {before:.1%} to {now:.1%}")
    now, before = current.get("error_rate"), baseline.get("error_rate")
    if now is not None and before is not None and now > before + tolerance:
        problems.append(f"error_rate rose from {before:.1%} to {now:.1%}")
    now, before = current.get("latency_p95_s"), baseline.get("latency_p95_s")
    if now and before and now > before * (1 + latency_tolerance):
        problems.append(f"latency_p95_s rose from {before:.2f}s to {now:.2f}s")
    return problems
