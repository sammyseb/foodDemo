"""The eval harness: scoring rules and a full run with a rule-based fake model."""

import json
import re

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from evals import run as eval_run
from evals.scoring import find_regressions, fuzzy_contains, score_case
from tests.conftest import FakeToolFactory, make_factory, structured_search


def case(category="cuisine_city", search=True, location="Seattle", cuisine="italian", ask=False, route=None):
    return {
        "id": "x", "category": category, "query": "q",
        "expect": {"route": route or ("chat" if category == "chat" else "search"), "search": search,
                   "location": location, "cuisine": cuisine, "ask_location": ask},
    }


PLACES = [
    {"name": "Pasta Place", "address": "1 Pike St, Seattle", "cuisine": ["italian"]},
    {"name": "Taco Town", "address": "2 Pine St, Seattle", "cuisine": ["mexican"]},
]


def test_fuzzy_contains_allows_small_typos():
    assert fuzzy_contains("italian in seatle", "Seattle")
    assert fuzzy_contains("Capitol Hill, Seattle", "capitol hill")
    assert not fuzzy_contains("Portland", "Seattle")


def test_good_search_scores_full_marks_except_mixed_cuisine():
    result = {
        "route": "search",
        "model_tool_calls": [{"name": "osm_restaurant_search", "args": {"location": "Seattle", "cuisine": "italian"}}],
        "restaurants": PLACES,
        "response": "Try **Pasta Place** for great **Italian** food in **Seattle**.",
    }
    s = score_case(case(), result)
    assert (s["intent"], s["tool_selection"], s["tool_args"], s["search_success"], s["grounded"]) == (1, 1, 1, 1, 1)
    # Grounded 1, cuisine 1/2 of places, city 2/2.
    assert s["relevance"] == (1 + 0.5 + 1) / 3


def test_places_with_missing_fields_are_scored():
    result = {
        "route": "search",
        "model_tool_calls": [{"name": "osm_restaurant_search", "args": {"location": "Seattle", "cuisine": "italian"}}],
        "restaurants": [{"name": "Nameless Cuisine", "address": None, "cuisine": None}],
        "response": "Found one.",
    }
    s = score_case(case(), result)
    assert s["search_success"] == 1 and s["relevance"] == (1 + 0 + 0) / 3


def test_invented_restaurant_and_wrong_place_are_caught():
    result = {
        "route": "search",
        "model_tool_calls": [{"name": "osm_restaurant_search", "args": {"location": "Portland"}}],
        "restaurants": PLACES,
        "response": "Try **Canlis**, the best in town.",
    }
    s = score_case(case(), result)
    assert s["tool_selection"] == 1 and s["tool_args"] == 0 and s["grounded"] == 0


def test_skipped_tool_counts_against_the_model_even_if_safeguard_found_results():
    result = {"route": "search", "model_tool_calls": [], "searched_by": "safeguard", "restaurants": PLACES, "response": "ok"}
    s = score_case(case(), result)
    assert s["tool_selection"] == 0 and s["tool_args"] is None and s["search_success"] == 1


def test_chat_and_missing_place():
    chat = score_case(case("chat", search=False, location=None, cuisine=None),
                      {"route": "chat", "model_tool_calls": [], "restaurants": [], "response": "Hi!"})
    assert chat["tool_selection"] == 1 and chat["relevance"] == 1 and chat["search_success"] is None

    asks = score_case(case("no_location", search=False, location=None, cuisine="sushi", ask=True),
                      {"route": "search", "model_tool_calls": [], "restaurants": [], "response": "Where would you like to eat?"})
    assert asks["tool_selection"] == 1 and asks["relevance"] == 1
    guesses = score_case(case("no_location", search=False, location=None, cuisine="sushi", ask=True),
                         {"route": "search", "model_tool_calls": [{"name": "osm_restaurant_search", "args": {"location": "Tokyo"}}],
                          "restaurants": PLACES, "response": "Here are some."})
    assert guesses["tool_selection"] == 0 and guesses["relevance"] == 0


def test_regressions():
    base = {"tool_selection_accuracy": 0.80, "answer_relevance": 0.7, "error_rate": 0.0, "latency_p95_s": 10.0}
    assert find_regressions({**base, "tool_selection_accuracy": 0.78}, base) == []
    problems = find_regressions(
        {**base, "tool_selection_accuracy": 0.70, "error_rate": 0.10, "latency_p95_s": 20.0}, base
    )
    assert len(problems) == 3 and "tool_selection_accuracy fell from 80.0% to 70.0%" in problems[0]


class RuleModel(BaseChatModel):
    """A fake model that follows simple rules, and skips the tool for 'Boston'."""

    @property
    def _llm_type(self) -> str:
        return "rules"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        system = messages[0].text if messages else ""
        last = messages[-1]
        user = next((m.text for m in reversed(messages) if m.type == "human"), "")
        if "router" in system:
            is_food = re.search(r"restaurant|food|sushi|pizza", user, re.I)
            place = re.search(r" in ([A-Z][a-z]+)", user)
            entities = {"location": place.group(1)} if place else {}
            reply = AIMessage(content=json.dumps({"intent": "search" if is_food else "chat", "entities": entities}))
        elif isinstance(last, ToolMessage):
            reply = AIMessage(content="Try **Real Place**.")
        elif "restaurant specialist" in system or "search specialist" in system:
            place = re.search(r" in ([A-Z][a-z]+)", user)
            if place and place.group(1) != "Boston":
                reply = AIMessage(content="", tool_calls=[{"name": "structured_search", "args": {"location": place.group(1)}, "id": "c1"}])
            else:
                reply = AIMessage(content="Where would you like to eat?")
        else:
            reply = AIMessage(content="Hello!")
        return ChatResult(generations=[ChatGeneration(message=reply)])


async def test_full_run_writes_reports_and_flags_regressions(tmp_path):
    dataset = tmp_path / "data.jsonl"
    rows = [
        {"id": "a", "category": "city_only", "query": "restaurants in Seattle",
         "expect": {"route": "search", "search": True, "location": "Seattle", "cuisine": None, "ask_location": False}},
        {"id": "b", "category": "city_only", "query": "food in Boston",
         "expect": {"route": "search", "search": True, "location": "Boston", "cuisine": None, "ask_location": False}},
        {"id": "c", "category": "chat", "query": "hello",
         "expect": {"route": "chat", "search": False, "location": None, "cuisine": None, "ask_location": False}},
        {"id": "d", "category": "no_location", "query": "find me sushi",
         "expect": {"route": "search", "search": False, "location": None, "cuisine": "sushi", "ask_location": True}},
    ]
    dataset.write_text("\n".join(json.dumps(r) for r in rows))
    out = tmp_path / "results"

    def factory():
        return make_factory(RuleModel(), FakeToolFactory([structured_search]))

    code = await eval_run.main(["--dataset", str(dataset), "--out", str(out), "--label", "base"], factory=factory())
    assert code == 0
    report = json.loads((out / "base.json").read_text())
    overall = report["summary"]["overall"]
    # Boston: the model skipped the tool (3 of 4 right); the safeguard searched instead.
    assert overall["tool_selection_accuracy"] == 0.75
    assert overall["safeguard_rescues"] == 1
    assert overall["intent_accuracy"] == 1.0
    assert report["results"][1]["searched_by"] == "safeguard"
    assert report["results"][1]["model_answer"] == "Where would you like to eat?"
    assert "| Tool-selection accuracy (model's own choice) | 75.0% |" in (out / "base.md").read_text()

    # A baseline that was better makes the run fail.
    better = json.loads((out / "base.json").read_text())
    better["summary"]["overall"]["tool_selection_accuracy"] = 1.0
    (tmp_path / "better.json").write_text(json.dumps(better))
    code = await eval_run.main(
        ["--dataset", str(dataset), "--out", str(out), "--label", "next", "--baseline", str(tmp_path / "better.json")],
        factory=factory(),
    )
    assert code == 1
    assert "tool_selection_accuracy fell from 100.0% to 75.0%" in (out / "next.md").read_text()


def test_sample_spreads_over_categories():
    cases = eval_run.load_dataset()
    step = len(cases) / 12
    sample = [cases[int(i * step)] for i in range(12)]
    assert {c["category"] for c in sample} == {c["category"] for c in cases}


def test_dataset_is_well_formed():
    cases = eval_run.load_dataset()
    assert len(cases) == 120
    assert len({c["id"] for c in cases}) == 120
    for c in cases:
        e = c["expect"]
        assert e["route"] in ("search", "chat")
        assert e["search"] == (c["category"] in ("cuisine_city", "city_only", "neighbourhood"))
        assert bool(e["location"]) == e["search"]
