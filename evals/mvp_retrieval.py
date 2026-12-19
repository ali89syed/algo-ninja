"""Small deterministic retrieval evaluation; run from repository root."""
from algoninja.rag.knowledge import retrieve

CASES = [
    ("What is an EMA crossover?", "ema_momentum.md"),
    ("ATR risk sizing", "atr_risk.md"),
    ("research news replay", "research_and_replay.md"),
]
def main():
    rr=[]
    for query,expected in CASES:
        hits=[d["source"] for d in retrieve(query)]
        score=1/(hits.index(expected)+1) if expected in hits else 0
        rr.append(score)
        print(f"{query}: {hits} RR={score:.2f}")
    print(f"MRR: {sum(rr)/len(rr):.2f}")
    assert all(rr), "Expected note missing"
if __name__=="__main__":
    main()
