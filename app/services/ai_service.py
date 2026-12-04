import math
import os
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import requests


KNOWLEDGE_CORPUS: List[Dict[str, str]] = [
    {
        "id": "kb-cooked-meals",
        "title": "Cooked Meals Safety & Shelf-Life",
        "category": "Cooked Meals",
        "content": (
            "Freshly cooked meals such as rice, dal, roti, biryani, curry, khichdi, and sabzi "
            "must be kept covered in clean food-grade containers. Ambient safe collection window "
            "is typically 2 to 4 hours, or up to 8 hours if refrigerated below 5C. "
            "Always declare allergens such as dairy, nuts, or gluten."
        ),
    },
    {
        "id": "kb-bakery",
        "title": "Bakery & Bread Handling",
        "category": "Bakery",
        "content": (
            "Bakery items including bread, buns, pav, cakes, pastries, and biscuits should be "
            "packed in dry, sealed packaging away from moisture. Dry bakery items typically stay "
            "collectible for 8 to 24 hours; cream-based cakes require refrigeration and a 4 hour window."
        ),
    },
    {
        "id": "kb-fruits",
        "title": "Fresh Fruits Storage",
        "category": "Fruits",
        "content": (
            "Whole fresh fruits such as apples, bananas, mangoes, oranges, and papayas can be "
            "stored in ventilated crates for 12 to 48 hours. Pre-cut fruit platters spoil faster "
            "and must be refrigerated with a 3 to 4 hour pickup deadline."
        ),
    },
    {
        "id": "kb-vegetables",
        "title": "Vegetables & Produce Guidelines",
        "category": "Vegetables",
        "content": (
            "Surplus raw vegetables like tomatoes, potatoes, onions, carrots, and leafy greens "
            "should be sorted to remove bruised produce and kept cool and dry. Typical pickup "
            "window is 12 to 24 hours."
        ),
    },
    {
        "id": "kb-packaged",
        "title": "Packaged & Sealed Food Rules",
        "category": "Packaged Food",
        "content": (
            "Sealed packaged foods such as juice cartons, noodles, biscuits, dry rations, and "
            "canned items must have intact factory seals and valid best-before dates. Safe window "
            "is typically 24 to 72 hours depending on the label."
        ),
    },
    {
        "id": "kb-dairy",
        "title": "Dairy & Beverages Precautions",
        "category": "Dairy & Beverages",
        "content": (
            "Milk, curd, paneer, buttermilk, and lassi are temperature-sensitive perishables. "
            "They must remain chilled below 5C with a strict 2 to 4 hour collection window."
        ),
    },
    {
        "id": "kb-matching-policy",
        "title": "Smart NGO Matching Algorithm",
        "category": "Matching",
        "content": (
            "FoodBridge ranks verified NGOs on a 0 to 100 scale using five transparent factors: "
            "Location/Distance fit (30%), Pickup deadline urgency (25%), Quantity/capacity fit (20%), "
            "Food category alignment (15%), and Verification readiness (10%). Only verified NGOs are eligible."
        ),
    },
    {
        "id": "kb-lifecycle-rules",
        "title": "Donation Lifecycle & Safety Responsibility",
        "category": "Governance",
        "content": (
            "Donations move through Available, Requested, Accepted, Pickup Scheduled, Collected, and "
            "Completed states. Accepting one NGO request runs inside a database transaction so two NGOs "
            "cannot claim the same batch. AI assists categorization only; donors must confirm food suitability "
            "and receivers must inspect food at handover."
        ),
    },
    {
        "id": "kb-automation-mcp",
        "title": "n8n Automation & MCP Agent Integration",
        "category": "Architecture",
        "content": (
            "FoodBridge emits lifecycle webhooks to n8n when donations are created, requested, or accepted, "
            "and exposes an inbound n8n webhook to expire overdue listings automatically. An MCP stdio server "
            "exposes live donation, matching, and RAG tools to AI agents like OpenClaw."
        ),
    },
]

CATEGORY_KEYWORDS: Dict[str, Tuple[List[str], int, str]] = {
    "Cooked Meals": (
        ["rice", "dal", "roti", "biryani", "curry", "meal", "thali", "pulao", "khichdi", "sabzi", "chapati", "lunch", "dinner"],
        4,
        "Keep hot/covered in food-grade containers; collect within 4 hours.",
    ),
    "Bakery": (
        ["bread", "cake", "biscuit", "pastry", "bun", "pav", "muffin", "croissant", "bakery"],
        12,
        "Store in dry sealed containers away from heat and moisture.",
    ),
    "Fruits": (
        ["apple", "banana", "mango", "orange", "fruit", "grapes", "papaya", "guava"],
        24,
        "Keep in clean ventilated crates away from direct sunlight.",
    ),
    "Vegetables": (
        ["tomato", "potato", "onion", "vegetable", "carrot", "spinach", "cabbage", "produce"],
        24,
        "Keep dry and ventilated; remove damaged items before handover.",
    ),
    "Dairy & Beverages": (
        ["milk", "curd", "yogurt", "paneer", "cheese", "lassi", "buttermilk", "dairy"],
        3,
        "Must remain refrigerated below 5C until pickup.",
    ),
    "Packaged Food": (
        ["chips", "noodles", "juice", "packaged", "canned", "snack", "ration", "packet", "biscuits"],
        48,
        "Verify factory seals are intact and within printed best-before date.",
    ),
}

STOPWORDS = {
    "the", "and", "for", "with", "are", "that", "this", "from", "into", "can",
    "must", "how", "what", "when", "where", "which", "who", "is", "in", "on",
    "to", "of", "a", "an", "or", "be", "by", "as", "at", "it",
}


def _tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


class LocalTFIDFRetriever:
    """Lightweight pure-Python TF-IDF vector retriever for RAG without native deps."""

    def __init__(self, documents: List[Dict[str, str]]) -> None:
        self.documents = documents
        self.doc_tokens: List[List[str]] = []
        self.idf: Dict[str, float] = {}
        self.doc_vectors: List[Dict[str, float]] = []
        self._build_index()

    def _build_index(self) -> None:
        self.doc_tokens = [
            _tokenize(f"{doc.get('title', '')} {doc.get('category', '')} {doc.get('content', '')}")
            for doc in self.documents
        ]
        n_docs = max(len(self.documents), 1)
        df: Counter = Counter()
        for tokens in self.doc_tokens:
            for term in set(tokens):
                df[term] += 1
        self.idf = {
            term: math.log((n_docs + 1) / (freq + 1)) + 1.0
            for term, freq in df.items()
        }
        self.doc_vectors = [self._to_tfidf(tokens) for tokens in self.doc_tokens]

    def _to_tfidf(self, tokens: List[str]) -> Dict[str, float]:
        if not tokens:
            return {}
        counts = Counter(tokens)
        total = float(len(tokens))
        vec: Dict[str, float] = {}
        for term, cnt in counts.items():
            if term in self.idf:
                vec[term] = (cnt / total) * self.idf[term]
        return vec

    @staticmethod
    def _cosine(v1: Dict[str, float], v2: Dict[str, float]) -> float:
        if not v1 or not v2:
            return 0.0
        dot = sum(val * v2.get(term, 0.0) for term, val in v1.items())
        norm1 = math.sqrt(sum(val * val for val in v1.values()))
        norm2 = math.sqrt(sum(val * val for val in v2.values()))
        if norm1 == 0.0 or norm2 == 0.0:
            return 0.0
        return dot / (norm1 * norm2)

    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        q_vec = self._to_tfidf(_tokenize(query))
        scored: List[Tuple[float, Dict[str, str]]] = []
        for idx, doc_vec in enumerate(self.doc_vectors):
            sim = self._cosine(q_vec, doc_vec)
            if sim > 0.0:
                scored.append((sim, self.documents[idx]))
        scored.sort(key=lambda item: item[0], reverse=True)
        results: List[Dict[str, Any]] = []
        for sim, doc in scored[:top_k]:
            results.append({
                "id": doc["id"],
                "title": doc["title"],
                "category": doc.get("category", "General"),
                "content": doc["content"],
                "score": round(sim, 4),
            })
        return results


def _live_db_documents() -> List[Dict[str, str]]:
    """Collect live database state into RAG-searchable documents when inside app context."""
    docs: List[Dict[str, str]] = []
    try:
        from app.models import Donation, Organization

        available = Donation.query.filter(
            Donation.status.in_(["Available", "Requested"])
        ).limit(15).all()
        for d in available:
            docs.append({
                "id": f"live-donation-{d.id}",
                "title": f"Available Donation #{d.id}: {d.title}",
                "category": d.category,
                "content": (
                    f"{d.quantity} {d.unit} ({d.servings} servings) of {d.title} "
                    f"in {d.city}. Category: {d.category}. Expiry window: {d.hours_remaining()}h left. "
                    f"Storage: {d.storage_note}. Status: {d.status}."
                ),
            })

        verified_ngos = Organization.query.filter_by(verification_status="verified").limit(15).all()
        for ngo in verified_ngos:
            docs.append({
                "id": f"live-ngo-{ngo.id}",
                "title": f"Verified NGO: {ngo.organization_name}",
                "category": "NGO Directory",
                "content": (
                    f"{ngo.organization_name} located in {ngo.address}, {ngo.city}. "
                    f"Food needs: {ngo.food_needs}. Capacity: {ngo.capacity_servings} servings."
                ),
            })
    except Exception:
        # Outside Flask app context (e.g. isolated unit test), skip live DB chunks cleanly.
        pass
    return docs


def _call_external_llm(question: str, contexts: List[Dict[str, Any]]) -> Optional[str]:
    """Optionally enhance the RAG answer via an OpenAI-compatible API if configured."""
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        return None
    api_base = os.getenv("LLM_API_BASE", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    context_text = "\n\n".join(
        f"[{c['id']}] {c['title']}: {c['content']}" for c in contexts
    )
    try:
        resp = requests.post(
            f"{api_base}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "temperature": 0.2,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are FoodBridge Copilot. Answer concisely using ONLY the retrieved "
                            "context below. Cite chunk IDs in brackets. Never claim AI certifies food safety."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Context:\n{context_text}\n\nQuestion: {question}",
                    },
                ],
            },
            timeout=8,
        )
        if resp.status_code == 200:
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
    return None


def query_rag_assistant(question: str, top_k: int = 3, include_live_db: bool = True) -> Dict[str, Any]:
    """Retrieve grounded FoodBridge knowledge + live DB chunks and generate an answer."""
    clean_q = (question or "").strip()
    if not clean_q:
        return {
            "answer": "Please enter a question about food safety, donations, NGO matching, or workflows.",
            "sources": [],
            "mode": "validation",
        }

    corpus = list(KNOWLEDGE_CORPUS)
    if include_live_db:
        corpus.extend(_live_db_documents())

    retriever = LocalTFIDFRetriever(corpus)
    hits = retriever.search(clean_q, top_k=top_k)

    if not hits:
        return {
            "answer": (
                "No closely matching FoodBridge policy or live record was found for that query. "
                "Try asking about cooked meal shelf-life, NGO matching weights, pickup workflow, "
                "or current available donations."
            ),
            "sources": [],
            "mode": "local-tfidf-rag",
        }

    llm_answer = _call_external_llm(clean_q, hits)
    if llm_answer:
        return {
            "answer": llm_answer,
            "sources": hits,
            "mode": "llm+tfidf-rag",
        }

    summary_lines = [f"Based on FoodBridge RAG retrieval ({len(hits)} grounded sources):"]
    for hit in hits:
        summary_lines.append(f"- [{hit['id']}] {hit['title']}: {hit['content']}")
    summary_lines.append(
        "Note: AI provides guidance only; donors and NGOs must verify food condition at handover."
    )
    return {
        "answer": "\n".join(summary_lines),
        "sources": hits,
        "mode": "local-tfidf-rag",
    }


def categorize_food(food_name: str, description: str = "") -> str:
    """Classify food text into a FoodBridge category using keywords + RAG retrieval."""
    text = f"{food_name} {description}".lower()
    for category, (keywords, _, _) in CATEGORY_KEYWORDS.items():
        if any(word in text for word in keywords):
            return category

    # Fall back to TF-IDF RAG retrieval over category knowledge chunks
    retriever = LocalTFIDFRetriever(KNOWLEDGE_CORPUS[:6])
    hits = retriever.search(text, top_k=1)
    if hits and hits[0]["score"] >= 0.12:
        return hits[0]["category"]
    return "Other Food"


def suggest_food_metadata(
    title: str, description: str = "", storage_note: str = ""
) -> Dict[str, Any]:
    """Return AI-assisted category, shelf-life, storage advice, and RAG citations for confirmation."""
    category = categorize_food(title, description)
    _, default_hours, default_storage = CATEGORY_KEYWORDS.get(
        category, ([], 4, "Keep covered in clean containers and inspect before pickup.")
    )

    rag_result = query_rag_assistant(
        f"{title} {description} {category} storage shelf life", top_k=2, include_live_db=False
    )

    improved_desc = (description or "").strip()
    if not improved_desc and title.strip():
        improved_desc = (
            f"Surplus {title.strip()} ({category}) prepared hygienically and ready for timely pickup."
        )

    return {
        "suggested_category": category,
        "recommended_expiry_hours": default_hours,
        "suggested_storage_note": storage_note.strip() or default_storage,
        "suggested_description": improved_desc,
        "requires_human_confirmation": True,
        "safety_disclaimer": (
            "AI suggestion only — AI cannot certify food as safe or allergen-free. "
            "Please review and confirm all details before publishing."
        ),
        "rag_sources": rag_result.get("sources", []),
    }
