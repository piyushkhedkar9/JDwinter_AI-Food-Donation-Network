"""Evaluate FoodBridge RAG retrieval hit-rate across 20 domain Q&A pairs."""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.rag_service import query_rag

EVAL_SET = [
    ("How long can cooked meals like biryani be stored safely?", "policy-cooked-meals"),
    ("What temperature should cooked meals be chilled at?", "policy-cooked-meals"),
    ("Should allergens like dairy or nuts be declared?", "policy-cooked-meals"),
    ("How should bakery bread and buns be packed?", "policy-bakery"),
    ("How long do cream-filled pastries last?", "policy-bakery"),
    ("How should whole fresh fruits like mangoes be stored?", "policy-produce"),
    ("What is the pickup window for pre-cut fruit platters?", "policy-produce"),
    ("How should surplus vegetables like tomatoes be handled?", "policy-produce"),
    ("At what temperature must milk and paneer be stored?", "policy-dairy"),
    ("What is the collection window for dairy beverages like lassi?", "policy-dairy"),
    ("What is required for packaged food donations?", "policy-packaged"),
    ("How long is the pickup window for sealed dry rations?", "policy-packaged"),
    ("Can unverified NGOs request surplus donations?", "policy-ngo-operations"),
    ("What must NGOs inspect at handover?", "policy-ngo-operations"),
    ("What pickup verification code do NGOs use?", "policy-ngo-operations"),
    ("How does FoodBridge calculate NGO matching scores?", "policy-matching-rules"),
    ("What weight does Haversine distance have in matching?", "policy-matching-rules"),
    ("How does FoodBridge prevent two NGOs from claiming one batch?", "policy-matching-rules"),
    ("What weight does pickup deadline urgency have?", "policy-matching-rules"),
    ("What happens if a user asks about quantum physics?", None),  # Should refuse!
]


def main() -> None:
    hits = 0
    for idx, (question, expected_doc) in enumerate(EVAL_SET, 1):
        res = query_rag(question, top_k=3, log_interaction=False)
        if expected_doc is None:
            ok = res.get("refused") is True
        else:
            doc_ids = [s.get("doc_id") for s in res.get("sources", [])]
            ok = expected_doc in doc_ids
        hits += int(ok)
        print(f"[{idx:02d}] {'PASS' if ok else 'FAIL'} | {question}")

    rate = (hits / len(EVAL_SET)) * 100.0
    print(f"\nRAG Evaluation Hit-Rate: {hits}/{len(EVAL_SET)} ({rate:.1f}%)")


if __name__ == "__main__":
    main()
