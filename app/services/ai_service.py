from app.services.llm_service import classify_food_item
from app.services.rag_service import query_rag, suggest_donation_ai_metadata


def categorize_food(food_name: str, description: str = "") -> str:
    return classify_food_item(food_name, description)


def suggest_food_metadata(title: str, description: str = "", storage_note: str = "") -> dict:
    return suggest_donation_ai_metadata(title, description, storage_note)


def query_rag_assistant(question: str, top_k: int = 3, include_live_db: bool = True) -> dict:
    return query_rag(question, top_k=top_k)
