import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

ALLOWED_CATEGORIES = {
    "Cooked Meals",
    "Bakery",
    "Fruits",
    "Vegetables",
    "Dairy & Beverages",
    "Packaged Food",
    "Other Food",
}

CATEGORY_RULES: Dict[str, Tuple[List[str], int, str]] = {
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


def _call_openai_compatible(system_prompt: str, user_prompt: str, timeout: float = 6.0) -> Optional[str]:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        return None
    api_base = os.getenv("LLM_API_BASE", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    for attempt in range(2):
        try:
            resp = requests.post(
                f"{api_base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=timeout,
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            if attempt == 0:
                time.sleep(0.3)
    return None


def _call_gemini(system_prompt: str, user_prompt: str, timeout: float = 6.0) -> Optional[str]:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
    for attempt in range(2):
        try:
            resp = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                    "generationConfig": {"temperature": 0.2},
                },
                timeout=timeout,
            )
            if resp.status_code == 200:
                return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            if attempt == 0:
                time.sleep(0.3)
    return None


def call_configured_llm(system_prompt: str, user_prompt: str) -> Optional[str]:
    """Provider-agnostic LLM wrapper supporting OpenAI-compatible and Gemini APIs with retries."""
    return _call_openai_compatible(system_prompt, user_prompt) or _call_gemini(system_prompt, user_prompt)


def classify_food_item(title: str, description: str = "") -> str:
    text = f"{title} {description}".lower()
    for category, (keywords, _, _) in CATEGORY_RULES.items():
        if any(word in text for word in keywords):
            return category

    llm_raw = call_configured_llm(
        'Return JSON {"category": "<one of Cooked Meals, Bakery, Fruits, Vegetables, Dairy & Beverages, Packaged Food, Other Food>"}.',
        f"Title: {title}\nDescription: {description}",
    )
    if llm_raw:
        try:
            parsed = json.loads(llm_raw)
            if parsed.get("category") in ALLOWED_CATEGORIES:
                return parsed["category"]
        except Exception:
            if llm_raw.strip() in ALLOWED_CATEGORIES:
                return llm_raw.strip()
    return "Other Food"


def generate_food_description(title: str, category: str, storage_note: str = "") -> str:
    llm_desc = call_configured_llm(
        "Write one concise, factual sentence describing a surplus food donation listing for NGOs. Never claim food is certified safe.",
        f"Food: {title}, Category: {category}, Storage: {storage_note}",
    )
    if llm_desc:
        return llm_desc
    return f"Surplus {title.strip()} categorized under {category}, packed for prompt community distribution."


def generate_safety_checklist(category: str) -> List[str]:
    _, hours, storage = CATEGORY_RULES.get(
        category, ([], 4, "Keep covered in clean containers.")
    )
    return [
        f"Recommended collection window: within {hours} hours of preparation.",
        f"Storage requirement: {storage}",
        "Declare common allergens (dairy, nuts, gluten, soy) if present.",
        "Donor and receiving NGO must inspect packaging, aroma, and temperature at handover.",
    ]


def generate_donor_impact_summary(donor_name: str, total_donations: int, completed_donations: int, total_servings: int) -> str:
    prompt = (
        f"Donor: {donor_name}, Total Listings: {total_donations}, "
        f"Completed Deliveries: {completed_donations}, Total Servings: {total_servings}."
    )
    llm_text = call_configured_llm(
        "Summarize this food donor's community impact in 2 concise factual sentences without inventing numbers.",
        prompt,
    )
    if llm_text:
        return llm_text
    return (
        f"{donor_name} has published {total_donations} surplus food listings totaling {total_servings} servings, "
        f"with {completed_donations} completed community handovers."
    )


def generate_grounded_rag_answer(question: str, contexts: List[Dict[str, Any]]) -> Tuple[str, str]:
    context_block = "\n".join(f"[{c['chunk_id']}] {c['title']}: {c['content']}" for c in contexts)
    llm_ans = call_configured_llm(
        "You are the FoodBridge Safety & Policy Assistant. Answer using ONLY the provided context chunks and cite chunk IDs in brackets. Never certify food as safe.",
        f"Context:\n{context_block}\n\nQuestion: {question}",
    )
    if llm_ans:
        return llm_ans, "llm+vector-rag"

    lines = [f"Grounded answer from {len(contexts)} retrieved FoodBridge documents:"]
    for c in contexts:
        lines.append(f"- [{c['chunk_id']}] {c['title']}: {c['content']}")
    lines.append("Note: AI provides operational guidance only; donors and NGOs must verify food condition at handover.")
    return "\n".join(lines), "local-vector-rag"
