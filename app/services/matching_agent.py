import math
from typing import Any, Dict, List, Optional


def haversine_km(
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


def score_ngo_candidate(donation: Any, org: Any) -> Dict[str, Any]:
    """Controlled Food Matching Agent scoring an eligible NGO 0-100 with transparent reasons."""
    reasons: List[str] = []

    dist_km = haversine_km(
        getattr(donation, "latitude", None),
        getattr(donation, "longitude", None),
        getattr(org, "latitude", None),
        getattr(org, "longitude", None),
    )
    d_city = (getattr(donation, "city", "") or "").lower()
    d_addr = (getattr(donation, "address", "") or "").lower()
    o_city = (getattr(org, "city", "") or "").lower()
    o_addr = (getattr(org, "address", "") or "").lower()

    if dist_km is not None:
        if dist_km <= 3:
            loc_score = 30
            reasons.append(f"Very close ({dist_km} km away)")
        elif dist_km <= 8:
            loc_score = 23
            reasons.append(f"Nearby ({dist_km} km away)")
        elif dist_km <= 20:
            loc_score = 14
            reasons.append(f"Within city radius ({dist_km} km)")
        else:
            loc_score = 5
            reasons.append(f"Distant ({dist_km} km)")
    elif d_addr and o_addr and any(t in o_addr for t in d_addr.replace(",", " ").split() if len(t) > 3):
        loc_score = 26
        reasons.append("Same locality area")
    elif d_city and d_city == o_city:
        loc_score = 20
        reasons.append(f"Same city ({org.city})")
    else:
        loc_score = 8

    hours_left = (
        donation.hours_remaining()
        if hasattr(donation, "hours_remaining")
        else float(getattr(donation, "expiry_hours", 4) or 4)
    )
    if hours_left <= 0:
        urgency_score = 0
        reasons.append("Expired pickup window")
    elif hours_left <= 4 and loc_score >= 20:
        urgency_score = 25
        reasons.append("Optimal for urgent pickup window")
    else:
        urgency_score = 18

    ngo_profile = getattr(org.user, "ngo_profile", None) if getattr(org, "user", None) else None
    capacity = int(
        getattr(ngo_profile, "capacity_servings", None)
        or getattr(org, "capacity_servings", 50)
        or 50
    )
    needs = (
        getattr(ngo_profile, "food_needs", None)
        or getattr(org, "food_needs", "Cooked Meals")
        or ""
    ).lower()

    servings = int(getattr(donation, "servings", 0) or getattr(donation, "quantity", 0) or 1)
    if capacity >= servings:
        cap_score = 20
        reasons.append(f"Capacity ({capacity} servings) covers donation ({servings})")
    elif capacity >= servings * 0.6:
        cap_score = 12
        reasons.append(f"Partial capacity ({capacity}/{servings} servings)")
    else:
        cap_score = 5

    cat = (getattr(donation, "category", "") or "").lower()
    title = (getattr(donation, "title", "") or "").lower()
    if cat and cat in needs:
        cat_score = 15
        reasons.append(f"Requires '{donation.category}'")
    elif any(w in needs for w in title.split() if len(w) > 3):
        cat_score = 12
        reasons.append("Matches stated food keywords")
    else:
        cat_score = 6

    verified = getattr(org, "verification_status", "pending") == "verified"
    ver_score = 10 if verified else 0
    if verified:
        reasons.append("Admin-verified NGO")

    total = min(loc_score + urgency_score + cap_score + cat_score + ver_score, 100)
    return {
        "ngo_id": getattr(org, "id", None),
        "ngo_user_id": getattr(org, "user_id", None),
        "ngo": getattr(org, "organization_name", None) or getattr(org, "name", "NGO"),
        "city": getattr(org, "city", ""),
        "latitude": getattr(org, "latitude", None),
        "longitude": getattr(org, "longitude", None),
        "capacity_servings": capacity,
        "food_needs": needs,
        "distance_km": dist_km,
        "score": total,
        "breakdown": {
            "location": loc_score,
            "urgency": urgency_score,
            "capacity": cap_score,
            "category": cat_score,
            "verification": ver_score,
        },
        "reasons": reasons,
        "agent_policy": "Read-only recommendation; donor confirmation required.",
    }


def recommend_ngos_for_donation(
    donation: Any,
    organizations: List[Any],
    verified_only: bool = True,
    max_distance_km: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Controlled Matching Agent: filters eligible NGOs and ranks recommendations."""
    results: List[Dict[str, Any]] = []
    for org in organizations:
        if verified_only and getattr(org, "verification_status", "verified") != "verified":
            continue
        scored = score_ngo_candidate(donation, org)
        if (
            max_distance_km is not None
            and scored["distance_km"] is not None
            and scored["distance_km"] > max_distance_km
        ):
            continue
        results.append(scored)
    return sorted(results, key=lambda x: x["score"], reverse=True)
