import math
from typing import Any, Dict, List, Optional


def _haversine_km(
    lat1: Optional[float],
    lon1: Optional[float],
    lat2: Optional[float],
    lon2: Optional[float],
) -> Optional[float]:
    if None in (lat1, lon1, lat2, lon2):
        return None
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return round(r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def score_ngo_for_donation(donation: Any, ngo: Any) -> Dict[str, Any]:
    """Compute an explainable 0-100 match score between a donation and an NGO."""
    reasons: List[str] = []

    # 1. Location / Distance fit (30 pts)
    dist_km = _haversine_km(
        getattr(donation, "latitude", None),
        getattr(donation, "longitude", None),
        getattr(ngo, "latitude", None),
        getattr(ngo, "longitude", None),
    )
    donation_city = (getattr(donation, "city", "") or "").lower()
    donation_addr = (getattr(donation, "address", "") or "").lower()
    ngo_city = (getattr(ngo, "city", "") or "").lower()
    ngo_addr = (getattr(ngo, "address", "") or "").lower()

    if dist_km is not None:
        if dist_km <= 3:
            location_score = 30
            reasons.append(f"Very close ({dist_km} km away)")
        elif dist_km <= 8:
            location_score = 22
            reasons.append(f"Nearby ({dist_km} km away)")
        elif dist_km <= 20:
            location_score = 12
            reasons.append(f"Same region ({dist_km} km away)")
        else:
            location_score = 5
    elif donation_addr and ngo_addr and any(
        tok in ngo_addr for tok in donation_addr.replace(",", " ").split() if len(tok) > 3
    ):
        location_score = 28
        reasons.append("Locality address overlap")
    elif donation_city and donation_city == ngo_city:
        location_score = 20
        reasons.append(f"Same city ({ngo.city})")
    else:
        location_score = 8

    # 2. Deadline / Pickup urgency fit (25 pts)
    hours_left = (
        donation.hours_remaining()
        if hasattr(donation, "hours_remaining")
        else float(getattr(donation, "expiry_hours", 4) or 4)
    )
    if hours_left <= 4 and location_score >= 20:
        urgency_score = 25
        reasons.append("Nearby for urgent pickup window")
    elif hours_left > 0:
        urgency_score = 18
    else:
        urgency_score = 0

    # 3. Quantity / Capacity fit (20 pts)
    servings = int(getattr(donation, "servings", 0) or getattr(donation, "quantity", 0) or 1)
    capacity = int(getattr(ngo, "capacity_servings", 50) or 50)
    if capacity >= servings:
        capacity_score = 20
        reasons.append(f"Capacity ({capacity}) covers {servings} servings")
    elif capacity >= servings * 0.6:
        capacity_score = 12
        reasons.append(f"Partial capacity ({capacity}/{servings} servings)")
    else:
        capacity_score = 5

    # 4. Food category & need fit (15 pts)
    needs = (getattr(ngo, "food_needs", "") or "").lower()
    category = (getattr(donation, "category", "") or "").lower()
    title = (getattr(donation, "title", "") or getattr(donation, "food_name", "") or "").lower()
    if category and category in needs:
        category_score = 15
        reasons.append(f"Needs match category '{donation.category}'")
    elif any(word in needs for word in title.split() if len(word) > 3):
        category_score = 12
        reasons.append("Needs match food item keywords")
    else:
        category_score = 6

    # 5. Verification readiness (10 pts)
    verified = getattr(ngo, "verification_status", "verified") == "verified"
    verification_score = 10 if verified else 0
    if verified:
        reasons.append("Verified NGO profile")

    total = min(
        location_score + urgency_score + capacity_score + category_score + verification_score,
        100,
    )

    ngo_name = getattr(ngo, "organization_name", None) or getattr(ngo, "name", "NGO")
    return {
        "ngo_id": getattr(ngo, "id", None),
        "ngo_user_id": getattr(ngo, "user_id", None),
        "ngo": ngo_name,
        "city": getattr(ngo, "city", ""),
        "capacity_servings": capacity,
        "distance_km": dist_km,
        "score": total,
        "breakdown": {
            "location": location_score,
            "urgency": urgency_score,
            "capacity": capacity_score,
            "category": category_score,
            "verification": verification_score,
        },
        "reasons": reasons,
    }


def match_ngos(donation: Any, ngos: List[Any], verified_only: bool = True) -> List[Dict[str, Any]]:
    """Rank eligible NGOs for a donation using weighted explainable scoring."""
    matches: List[Dict[str, Any]] = []
    for ngo in ngos:
        if verified_only and hasattr(ngo, "verification_status"):
            if ngo.verification_status != "verified":
                continue
        matches.append(score_ngo_for_donation(donation, ngo))

    return sorted(matches, key=lambda x: x["score"], reverse=True)
