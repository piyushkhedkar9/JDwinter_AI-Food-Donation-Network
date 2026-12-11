"""Controlled in-app Tool Gateway (inspired by OpenClaw RBAC tool-calling)."""

import json
from typing import Any, Dict, List

from app import db
from app.models import AIInteractionHistory, Complaint, Donation, Organization, User
from app.services.rag_service import query_rag

ROLE_TOOL_PERMISSIONS: Dict[str, List[str]] = {
    "guest": ["explain_platform", "search_guidelines"],
    "donor": ["explain_platform", "search_guidelines", "list_my_donations"],
    "ngo": ["explain_platform", "search_guidelines", "list_available_donations", "list_verified_ngos"],
    "volunteer": ["explain_platform", "search_guidelines", "list_available_donations"],
    "admin": [
        "explain_platform",
        "search_guidelines",
        "list_available_donations",
        "list_verified_ngos",
        "admin_platform_summary",
    ],
}


def run_tool_gateway(query: str, user: Any = None) -> Dict[str, Any]:
    clean_q = (query or "").strip()
    role = getattr(user, "role", "guest") if user else "guest"
    allowed_tools = ROLE_TOOL_PERMISSIONS.get(role, ROLE_TOOL_PERMISSIONS["guest"])

    q_lower = clean_q.lower()
    executed_tools: List[str] = []
    tool_outputs: Dict[str, Any] = {}

    if any(k in q_lower for k in ["admin", "pending", "complaint", "summary", "stats", "users"]):
        if "admin_platform_summary" in allowed_tools:
            executed_tools.append("admin_platform_summary")
            tool_outputs["admin_summary"] = {
                "total_users": User.query.count(),
                "pending_ngos": Organization.query.filter_by(verification_status="pending").count(),
                "open_complaints": Complaint.query.filter_by(status="Open").count(),
                "active_donations": Donation.query.filter(
                    Donation.status.in_(["Available", "Requested", "Accepted"])
                ).count(),
            }
        else:
            tool_outputs["permission_notice"] = f"Role '{role}' is not authorized for admin operational metrics."

    if any(k in q_lower for k in ["available", "food", "donation", "listings", "nearby"]):
        if "list_available_donations" in allowed_tools:
            executed_tools.append("list_available_donations")
            items = Donation.query.filter(Donation.status.in_(["Available", "Requested"])).limit(8).all()
            tool_outputs["available_donations"] = [
                {"id": d.id, "title": d.title, "servings": d.servings, "city": d.city} for d in items
            ]

    if any(k in q_lower for k in ["ngo", "receiver", "organization", "verified"]):
        if "list_verified_ngos" in allowed_tools:
            executed_tools.append("list_verified_ngos")
            orgs = Organization.query.filter_by(verification_status="verified").limit(8).all()
            tool_outputs["verified_ngos"] = [{"id": o.id, "name": o.organization_name, "city": o.city} for o in orgs]

    executed_tools.append("search_guidelines")
    rag_res = query_rag(clean_q, top_k=2, log_interaction=False)

    parts: List[str] = [f"FoodBridge Tool Gateway (Role: {role}, Permitted tools: {', '.join(executed_tools)})"]
    if "permission_notice" in tool_outputs:
        parts.append(f"Access Control: {tool_outputs['permission_notice']}")
    if "admin_summary" in tool_outputs:
        s = tool_outputs["admin_summary"]
        parts.append(f"Admin Snapshot -> Users: {s['total_users']}, Pending NGOs: {s['pending_ngos']}, Active Donations: {s['active_donations']}.")
    parts.append(rag_res["answer"])
    final_answer = "\n\n".join(parts)

    db.session.add(
        AIInteractionHistory(
            user_id=getattr(user, "id", None),
            feature_name="tool_gateway",
            query_text=clean_q,
            response_text=final_answer,
            sources_json=json.dumps(rag_res.get("sources", [])),
            model_mode="tool-gateway-rbac",
        )
    )
    db.session.commit()

    return {
        "role": role,
        "allowed_tools": allowed_tools,
        "executed_tools": executed_tools,
        "answer": final_answer,
        "sources": rag_res.get("sources", []),
    }
