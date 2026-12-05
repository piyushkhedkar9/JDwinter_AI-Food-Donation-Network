import re
from typing import Any, Dict, Optional, Tuple


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email(email: str) -> bool:
    return bool(EMAIL_RE.match((email or "").strip()))


def validate_coordinates(
    lat: Any, lng: Any
) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    if lat in (None, "") or lng in (None, ""):
        return None, None, None
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return None, None, "Latitude and longitude must be valid numbers."
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lng_f <= 180.0):
        return None, None, "Coordinates out of valid geographic bounds."
    return lat_f, lng_f, None


def validate_donation_payload(payload: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    title = (payload.get("title") or "").strip()
    if len(title) < 3:
        return None, "Food title must be at least 3 characters."

    try:
        quantity = int(payload.get("quantity", 0))
    except (TypeError, ValueError):
        return None, "Quantity must be a valid integer."
    if quantity <= 0 or quantity > 100000:
        return None, "Quantity must be between 1 and 100,000."

    try:
        servings = int(payload.get("servings") or quantity)
    except (TypeError, ValueError):
        return None, "Servings must be a valid integer."
    if servings <= 0 or servings > 100000:
        return None, "Servings must be between 1 and 100,000."

    try:
        expiry_hours = int(payload.get("expiry_hours", 4))
    except (TypeError, ValueError):
        return None, "Expiry hours must be a valid integer."
    if expiry_hours <= 0 or expiry_hours > 168:
        return None, "Expiry hours must be between 1 and 168."

    if not payload.get("donor_safety_confirmed", True):
        return None, "Donor must confirm food suitability declaration before publishing."

    address = (payload.get("address") or "").strip()
    if not address:
        return None, "Pickup address is required."

    lat, lng, coord_err = validate_coordinates(payload.get("latitude"), payload.get("longitude"))
    if coord_err:
        return None, coord_err

    cleaned = dict(payload)
    cleaned["title"] = title
    cleaned["quantity"] = quantity
    cleaned["servings"] = servings
    cleaned["expiry_hours"] = expiry_hours
    cleaned["address"] = address
    cleaned["latitude"] = lat
    cleaned["longitude"] = lng
    return cleaned, None
