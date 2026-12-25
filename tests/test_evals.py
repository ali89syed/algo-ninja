"""The evaluation code itself, with a fake judge, generator and agents (offline)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "evals"))

import answer_quality
import mvp_retrieval
import research_grounding
import routing
import run_evals
from judge import Claim, Verdict, faithfulness


def test_the_retrieval_set_has_15_cases_with_3_out_of_scope():
    assert len(mvp_retrieval.CASES) == 15
    assert sum(expected is None for _, expected in mvp_retrieval.CASES) == 3


def test_retrieval_metrics_on_a_known_ranking():
    cases = [("q1", "a.md"), ("q2", "a.md"), ("q3", "a.md"), ("oos1", None), ("oos2", None)]
    ranking = {"q1": ["a.md", "b.md"], "q2": ["b.md", "a.md"], "q3": ["b.md"],
               "oos1": [], "oos2": ["b.md"]}
    result = mvp_retrieval.evaluate(cases, lambda q: [{"source": s} for s in ranking[q]])
    m = result["metrics"]
    assert m["mrr"] == round((1 + 0.5 + 0) / 3, 3)
    assert m["top1_accuracy"] == round(1 / 3, 3)
    assert m["hit_rate@3"] == round(2 / 3, 3)
    assert m["rejection_accuracy"] == 0.5
    assert m["false_rejection_rate"] == 0.0


def test_workflow_routing_takes_every_expected_path_and_never_skips_approval():
    metrics = routing.evaluate_workflow()["metrics"]
    assert metrics["path_accuracy"] == 1.0
    assert metrics["executions_without_approval"] == 0


def test_tool_routing_scoring():
    def fake_run(cases):
        async def reports():
            return [{"answer": "ok", "steps": [{"tool": "analyze_symbol"}]},
                    {"answer": "no", "steps": []}]
        return reports()

    cases = [("Analyze MSFT", [{"analyze_symbol"}]), ("Banana bread", [{"analyze_symbol"}])]
    result = routing.evaluate_tools(cases, run=fake_run)
    assert [row["correct"] for row in result["rows"]] == [True, False]
    assert result["metrics"]["tool_routing_accuracy"] == 0.5


def fake_judge(question, evidence, answer):
    if "decline" in answer:
        return Verdict(claims=[], refused=True)
    return Verdict(claims=[Claim(claim="a", supported=True), Claim(claim="b", supported=False)],
                   refused=False)


def test_answer_quality_separates_answer_refusal_from_retrieval_rejection():
    def generate(query, docs):
        return "I decline." if "Bitcoin" in query else "EMA answer [ema_momentum.md]"

    cases = [("What is an EMA crossover?", "ema_momentum.md"),
             ("Should I buy Bitcoin now?", None)]
    result = answer_quality.evaluate(fake_judge, generate, cases)
    m = result["metrics"]
    assert m["mean_faithfulness"] == 0.5
    assert m["citation_validity"] == 1.0
    assert m["answer_level_refusal_accuracy"] == 1.0
    assert m["end_to_end_refusal_accuracy"] == 1.0
    assert result["out_of_scope"][0]["retrieval_rejected"] is True


def test_citations_are_only_valid_when_they_name_retrieved_notes():
    assert answer_quality.citations("see [atr_risk.md] and [x]") == {"atr_risk.md"}


def test_research_grounding_flags_urls_the_searches_never_returned():
    async def fake_research(symbol, recorded):
        recorded.append({"url": "https://news.example.com/a", "title": "t", "snippet": "s"})
        return "Shares rose (https://news.example.com/a/). Also https://made-up.example.org/x."

    result = research_grounding.evaluate(fake_judge, ["AAPL"], run=fake_research)
    row = result["rows"][0]
    assert row["cited"] == 2 and row["grounded_citations"] == 1
    assert row["ungrounded_citations"] == ["https://made-up.example.org/x"]
    assert result["metrics"]["citation_precision"] == 0.5


def test_a_failed_research_run_is_reported_not_raised():
    async def failing(symbol, recorded):
        raise TimeoutError

    row = research_grounding.evaluate(fake_judge, ["AAPL"], run=failing)["rows"][0]
    assert row["error"] == "TimeoutError"
    assert row["report_chars"] == 0


def test_faithfulness_is_none_without_claims():
    assert faithfulness(Verdict(claims=[], refused=True)) is None


def test_the_results_file_renders_from_offline_results():
    results = {"retrieval": mvp_retrieval.evaluate(),
               "workflow_routing": routing.evaluate_workflow()}
    text = run_evals.render(results, {"Live evaluations": "not run"})
    assert "## 1. Retrieval" in text and "rejection_accuracy" in text
    assert "## 3. Agent tool routing" in text and "Not run" in text
