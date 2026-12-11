import json
import os
from typing import Any, Dict, List, Optional

from flask import current_app

from app import db
from app.models import AIInteractionHistory, AIUsageLog, Donation, Organization
from app.services.llm_service import (
    CATEGORY_RULES,
    classify_food_item,
    generate_food_description,
    generate_grounded_rag_answer,
    generate_safety_checklist,
)
from app.services.vector_db_service import LocalVectorDatabase

MIN_RAG_CONFIDENCE = 0.08

BASE_KNOWLEDGE_DOCS: List[Dict[str, str]] = [
    {
        "id": "policy-cooked-meals",
        "title": "Cooked Meals Safety & Shelf-Life",
        "category": "Cooked Meals",
        "doc_type": "food_safety",
        "content": (
            "Freshly cooked meals including rice, dal, roti, biryani, curry, khichdi, and sabzi "
            "must be stored in clean, covered food-grade containers. Ambient collection window is "
            "2 to 4 hours, or up to 8 hours when chilled below 5C. Common allergens (dairy, nuts, gluten) must be declared."
        ),
    },
    {
        "id": "policy-bakery",
        "title": "Bakery & Bread Storage Guidelines",
        "category": "Bakery",
        "doc_type": "food_safety",
        "content": (
            "Bakery items such as bread, buns, pav, biscuits, and dry cakes should be sealed in dry "
            "packaging away from moisture. Typical safe collection window is 8 to 24 hours; cream-filled "
            "pastries require refrigeration and a 4 hour pickup window."
        ),
    },
    {
        "id": "policy-produce",
        "title": "Fresh Fruits & Vegetables Handling",
        "category": "Fruits",
        "doc_type": "food_safety",
        "content": (
            "Whole fruits and raw vegetables (apples, bananas, mangoes, tomatoes, potatoes, onions) "
            "should be sorted to remove bruised items and stored in ventilated crates for 12 to 48 hours. "
            "Pre-cut fruit requires chilling and collection within 3 to 4 hours."
        ),
    },
    {
        "id": "policy-dairy",
        "title": "Dairy & Perishable Beverages",
        "category": "Dairy & Beverages",
        "doc_type": "food_safety",
        "content": (
            "Milk, paneer, curd, buttermilk, and lassi must stay refrigerated below 5C at all times "
            "and be collected within 2 to 4 hours."
        ),
    },
    {
        "id": "policy-packaged",
        "title": "Packaged & Sealed Food Policy",
        "category": "Packaged Food",
        "doc_type": "food_safety",
        "content": (
            "Packaged dry rations, juice cartons, noodles, and canned goods must have intact factory "
            "seals and valid best-before dates, with pickup windows from 24 to 72 hours."
        ),
    },
    {
        "id": "policy-ngo-operations",
        "title": "NGO Operational & Verification Guidelines",
        "category": "Operations",
        "doc_type": "ngo_guideline",
        "content": (
            "Only admin-verified NGOs can request surplus donations. NGOs must inspect packaging, "
            "temperature, and aroma at handover, verify the 6-character pickup code, and record "
            "distribution counts and beneficiary groups served."
        ),
    },
    {
        "id": "policy-matching-rules",
        "title": "Controlled NGO Matching & Anti-Duplicate Rules",
        "category": "Operations",
        "doc_type": "platform_doc",
        "content": (
            "FoodBridge ranks eligible verified NGOs using Haversine geographic distance (30%), "
            "pickup deadline urgency (25%), serving capacity fit (20%), food need match (15%), and "
            "verification readiness (10%). Database transactions guarantee only one NGO wins each batch."
        ),
    },
]


def _build_corpus(include_docs_dir: bool = True, include_live_db: bool = True) -> List[Dict[str, str]]:
    docs = list(BASE_KNOWLEDGE_DOCS)
    if include_docs_dir:
        docs_dir = os.path.join(os.path.abspath(os.path.dirname(__file__)), "..", "..", "docs")
        if os.path.isdir(docs_dir):
            for fname in sorted(os.listdir(docs_dir)):
                if fname.endswith(".md") and fname != "AI_USAGE_LOG.md":
                    try:
                        with open(os.path.join(docs_dir, fname), "r", encoding="utf-8") as fh:
                            docs.append({
                                "id": f"doc-{fname.lower().replace('.md', '')}",
                                "title": f"Documentation: {fname}",
                                "category": "Documentation",
                                "doc_type": "platform_doc",
                                "content": fh.read()[:2400],
                            })
                    except Exception:
                        pass
    if include_live_db:
        try:
            for d in Donation.query.filter(Donation.status.in_(["Available", "Requested"])).limit(15).all():
                docs.append({
                    "id": f"live-donation-{d.id}",
                    "title": f"Live Donation #{d.id}: {d.title}",
                    "category": d.category,
                    "doc_type": "live_donation",
                    "content": f"{d.quantity} {d.unit} ({d.servings} servings) in {d.city}. Category: {d.category}. {d.hours_remaining()}h remaining.",
                })
            for org in Organization.query.filter_by(verification_status="verified").limit(15).all():
                docs.append({
                    "id": f"live-ngo-{org.id}",
                    "title": f"Verified NGO: {org.organization_name}",
                    "category": "Operations",
                    "doc_type": "live_ngo",
                    "content": f"{org.organization_name} in {org.city}.",
                })
        except Exception:
            pass
    return docs


def get_vector_db(include_live_db: bool = True) -> LocalVectorDatabase:
    store_path = None
    try:
        store_path = current_app.config.get("VECTOR_DB_PATH")
    except Exception:
        pass
    vdb = LocalVectorDatabase(store_path=store_path)
    vdb.index_documents(_build_corpus(include_docs_dir=True, include_live_db=include_live_db), persist=bool(store_path))
    return vdb


def _record_ai_usage(tool_name: str, task: str, prompt: str, output: str, validation: str, decision: str = "Accepted") -> None:
    try:
        db.session.add(
            AIUsageLog(
                tool_name=tool_name,
                task_performed=task,
                prompt_used=prompt[:1000],
                ai_output=output[:1000],
                validation_performed=validation,
                where_used="/api/v1/ai",
                decision_reason=decision,
                test_results="Runtime Logged",
            )
        )
        db.session.commit()
    except Exception:
        pass


def query_rag(
    question: str,
    top_k: int = 3,
    category_filter: Optional[str] = None,
    doc_type_filter: Optional[str] = None,
    user_id: Optional[int] = None,
    log_interaction: bool = True,
) -> Dict[str, Any]:
    clean_q = (question or "").strip()
    if not clean_q:
        return {"answer": "Please provide a question.", "sources": [], "mode": "validation", "refused": True}

    vdb = get_vector_db(include_live_db=True)
    hits = vdb.similarity_search(clean_q, top_k=top_k, category_filter=category_filter, doc_type_filter=doc_type_filter)

    top_score = hits[0]["score"] if hits else 0.0
    if not hits or top_score < MIN_RAG_CONFIDENCE:
        answer = (
            "I don't have enough confident context in the FoodBridge knowledge base to answer that safely. "
            "Please ask about food safety rules, shelf-life windows, NGO verification, or matching."
        )
        mode = "rag-refused-low-confidence"
        refused = True
    else:
        answer, mode = generate_grounded_rag_answer(clean_q, hits)
        refused = False

    if log_interaction:
        try:
            db.session.add(
                AIInteractionHistory(
                    user_id=user_id,
                    feature_name="rag_qa",
                    query_text=clean_q,
                    response_text=answer,
                    sources_json=json.dumps(hits),
                    model_mode=mode,
                )
            )
            db.session.commit()
        except Exception:
            pass
        _record_ai_usage("RAG", "Food Safety & Policy Q&A", clean_q, answer, f"Top cosine={top_score}", "Refused (low confidence)" if refused else "Accepted")

    return {"answer": answer, "sources": hits, "mode": mode, "refused": refused}


def suggest_donation_ai_metadata(
    title: str, description: str = "", storage_note: str = "", user_id: Optional[int] = None
) -> Dict[str, Any]:
    category = classify_food_item(title, description)
    _, default_hours, default_storage = CATEGORY_RULES.get(
        category, ([], 4, "Keep covered in clean containers and inspect before handover.")
    )
    final_storage = storage_note.strip() or default_storage
    final_desc = description.strip() or generate_food_description(title, category, final_storage)
    checklist = generate_safety_checklist(category)

    vdb = get_vector_db(include_live_db=False)
    sources = vdb.similarity_search(f"{title} {category} storage shelf life", top_k=2)

    result = {
        "suggested_category": category,
        "recommended_expiry_hours": default_hours,
        "suggested_storage_note": final_storage,
        "suggested_description": final_desc,
        "safety_checklist": checklist,
        "requires_human_confirmation": True,
        "safety_disclaimer": "AI suggestion only — AI cannot certify food as safe or allergen-free. Donor confirmation is mandatory.",
        "rag_sources": sources,
    }
    _record_ai_usage("LLM API", "Donation Metadata Suggestion", title, json.dumps({"category": category, "hours": default_hours}), "Validated against ALLOWED_CATEGORIES")
    return result
