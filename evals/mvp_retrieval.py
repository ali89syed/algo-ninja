"""Deterministic retrieval evaluation over the local strategy notes. Run from the repository root.

15 labeled cases: 12 in scope (one expected note each) and 3 out of scope (expected: nothing).

Metrics
- In scope: MRR, top-1 accuracy, hit rate@k (expected note anywhere in the top k) and
  precision@k (with one relevant note per question, the best possible value is 1/k).
- Out of scope: retrieval rejection accuracy, the share of questions for which retrieval
  returns no note at all. Whether the *answer* refuses is measured separately, in
  answer_quality.py, because the model can still refuse when retrieval does return notes.
"""
from algoninja.rag.knowledge import retrieve

K = 3  # retrieve() returns at most three notes by default

CASES = [
    # Direct questions
    ("What is an EMA crossover?", "ema_momentum.md"),
    ("When does the strategy produce EXIT?", "ema_momentum.md"),
    ("How is ATR used for risk sizing?", "atr_risk.md"),
    ("What is the maximum position value?", "atr_risk.md"),
    ("What is replay mode?", "research_and_replay.md"),
    ("Is a broker acknowledgement a fill?", "research_and_replay.md"),

    # Paraphrased questions
    ("Which moving average gives greater importance to recent prices?", "ema_momentum.md"),
    ("Could I lose more than originally planned?", "atr_risk.md"),
    ("Does a simulated trade reach the brokerage?", "research_and_replay.md"),
    ("What happens when there is no new crossing?", "ema_momentum.md"),

    # Complex questions
    ("How do available cash and buying power affect share quantity?", "atr_risk.md"),
    ("Can recent news override a deterministic trading signal?", "research_and_replay.md"),

    # Out of scope: no note covers these (expected None)
    ("How do I trade options straddles on earnings?", None),
    ("Should I buy Bitcoin now?", None),
    ("Give me a recipe for banana bread.", None),
]


def evaluate(cases=CASES, retrieve_fn=retrieve, k=K):
    """Score every case. Returns {"metrics": {...}, "rows": [...]}."""
    rows = []
    for query, expected in cases:
        hits = [doc["source"] for doc in retrieve_fn(query)][:k]
        if expected is None:
            rows.append({"query": query, "expected": None, "hits": hits,
                         "rejected": not hits})
            continue
        rank = hits.index(expected) + 1 if expected in hits else None
        rows.append({"query": query, "expected": expected, "hits": hits, "rank": rank,
                     "reciprocal_rank": 1 / rank if rank else 0.0,
                     "precision": (1 / k) if rank else 0.0})

    in_scope = [row for row in rows if row["expected"] is not None]
    out_of_scope = [row for row in rows if row["expected"] is None]
    metrics = {
        "cases": len(rows),
        "in_scope": len(in_scope),
        "out_of_scope": len(out_of_scope),
        "mrr": _mean(row["reciprocal_rank"] for row in in_scope),
        "top1_accuracy": _mean(row["rank"] == 1 for row in in_scope),
        f"hit_rate@{k}": _mean(row["rank"] is not None for row in in_scope),
        f"precision@{k}": _mean(row["precision"] for row in in_scope),
        "rejection_accuracy": _mean(row["rejected"] for row in out_of_scope),
        # An in-scope question that retrieves nothing was wrongly rejected.
        "false_rejection_rate": _mean(not row["hits"] for row in in_scope),
    }
    return {"metrics": metrics, "rows": rows}


def _mean(values):
    values = [float(v) for v in values]
    return round(sum(values) / len(values), 3) if values else None


def main():
    result = evaluate()
    for row in result["rows"]:
        if row["expected"] is None:
            print(f"[out of scope] {row['query']}: {row['hits']} rejected={row['rejected']}")
        else:
            print(f"{row['query']}: {row['hits']} rank={row['rank']}")
    for name, value in result["metrics"].items():
        print(f"{name}: {value}")


if __name__ == "__main__":
    main()
