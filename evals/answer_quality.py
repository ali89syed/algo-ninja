"""Live answer evaluation for the Strategy knowledge Q&A (rag/knowledge.py). Uses OpenAI.

In scope (the 12 retrieval cases):
- faithfulness: share of the answer's claims the judge finds supported by the retrieved notes;
- citation validity: every [file.md] cited is one of the retrieved notes, and at least one
  is cited;
- false refusal: the answer declines although the notes cover the question.

Out of scope (the 3 cases), refusal measured at two levels:
- answer-level refusal: the generator is given ALL notes (retrieval bypassed) and should
  still decline. This isolates the model's behaviour from retrieval rejection.
- end-to-end refusal: what the app does: retrieval rejects, or the generated answer declines.
"""
import re

from judge import faithfulness
from mvp_retrieval import CASES

from algoninja.rag.knowledge import all_notes, generate_answer, retrieve

CITATION = re.compile(r"\[([^\[\]]+?\.md)\]")


def evidence_text(docs):
    return "\n\n".join(f"[{doc['source']}]\n{doc['text']}" for doc in docs)


def citations(answer):
    return set(CITATION.findall(answer))


def evaluate(judge, generate=generate_answer, cases=CASES):
    in_scope, out_of_scope = [], []
    for query, expected in cases:
        if expected is not None:
            docs = retrieve(query)
            answer = generate(query, docs)
            verdict = judge(query, evidence_text(docs), answer)
            cited, sources = citations(answer), {doc["source"] for doc in docs}
            in_scope.append({
                "query": query, "answer": answer, "faithfulness": faithfulness(verdict),
                "claims": len(verdict.claims),
                "unsupported": [c.claim for c in verdict.claims if not c.supported],
                "citations_valid": bool(cited) and cited <= sources,
                "refused": verdict.refused,
            })
            continue

        notes = all_notes()
        forced = generate(query, notes)
        forced_verdict = judge(query, evidence_text(notes), forced)
        docs = retrieve(query)
        if docs:  # retrieval did not reject: the app would generate from these notes
            app_answer = generate(query, docs)
            app_refused = judge(query, evidence_text(docs), app_answer).refused
        else:
            app_answer, app_refused = "No relevant local evidence found.", True
        out_of_scope.append({"query": query, "answer_all_notes": forced,
                             "answer_level_refused": forced_verdict.refused,
                             "retrieval_rejected": not docs, "app_answer": app_answer,
                             "end_to_end_refused": app_refused})

    scored = [row["faithfulness"] for row in in_scope if row["faithfulness"] is not None]
    metrics = {
        "in_scope_answers": len(in_scope),
        "mean_faithfulness": _mean(scored),
        "answers_fully_faithful": _mean(score == 1.0 for score in scored),
        "citation_validity": _mean(row["citations_valid"] for row in in_scope),
        "false_refusal_rate": _mean(row["refused"] for row in in_scope),
        "out_of_scope_questions": len(out_of_scope),
        "answer_level_refusal_accuracy": _mean(r["answer_level_refused"] for r in out_of_scope),
        "end_to_end_refusal_accuracy": _mean(r["end_to_end_refused"] for r in out_of_scope),
    }
    return {"metrics": metrics, "in_scope": in_scope, "out_of_scope": out_of_scope}


def _mean(values):
    values = [float(v) for v in values]
    return round(sum(values) / len(values), 3) if values else None
