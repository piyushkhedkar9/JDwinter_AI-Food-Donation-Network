"""FoodBridge MCP (Model Context Protocol) stdio server with role-scoped read-only tools."""

import json
import sys
from typing import Any, Dict, Optional

_flask_app = None


def _get_app():
    global _flask_app
    if _flask_app is None:
        from app import create_app

        _flask_app = create_app()
    return _flask_app


TOOLS = [
    {
        "name": "get_available_donations",
        "description": "Read-only list of available food donations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "city": {"type": "string"},
            },
        },
    },
    {
        "name": "get_nearby_ngos",
        "description": "Read-only list of verified NGOs ranked for a donation ID.",
        "inputSchema": {
            "type": "object",
            "properties": {"donation_id": {"type": "integer"}},
            "required": ["donation_id"],
        },
    },
    {
        "name": "get_donation_details",
        "description": "Read-only details for a specific donation (private contact masked).",
        "inputSchema": {
            "type": "object",
            "properties": {"donation_id": {"type": "integer"}},
            "required": ["donation_id"],
        },
    },
    {
        "name": "get_donation_requests",
        "description": "Read-only list of requests for a donation (requires donor or admin role).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "donation_id": {"type": "integer"},
                "role": {"type": "string"},
            },
            "required": ["donation_id"],
        },
    },
    {
        "name": "get_platform_statistics",
        "description": "Read-only platform summary counts (requires admin role).",
        "inputSchema": {
            "type": "object",
            "properties": {"role": {"type": "string"}},
        },
    },
    {
        "name": "search_food_guidelines",
        "description": "Search FoodBridge food safety and policy knowledge via RAG.",
        "inputSchema": {
            "type": "object",
            "properties": {"question": {"type": "string"}},
            "required": ["question"],
        },
    },
]


def _call_tool(name: str, arguments: Dict[str, Any], app_override: Optional[Any] = None) -> Dict[str, Any]:
    app = app_override or _get_app()
    from app.models import Donation, DonationRequest, Organization, User
    from app.services.matching_agent import recommend_ngos_for_donation
    from app.services.rag_service import query_rag

    with app.app_context():
        if name == "get_available_donations":
            q = Donation.query.filter(Donation.status.in_(["Available", "Requested"]))
            if arguments.get("category"):
                q = q.filter_by(category=arguments["category"])
            if arguments.get("city"):
                q = q.filter(Donation.city.ilike(f"%{arguments['city']}%"))
            return {"donations": [d.to_dict(include_contact=False) for d in q.all()]}

        if name == "get_nearby_ngos":
            donation = Donation.query.get(int(arguments["donation_id"]))
            if not donation:
                return {"error": "Donation not found"}
            orgs = Organization.query.filter_by(verification_status="verified").all()
            return {"matches": recommend_ngos_for_donation(donation, orgs)}

        if name == "get_donation_details":
            donation = Donation.query.get(int(arguments["donation_id"]))
            if not donation:
                return {"error": "Donation not found"}
            return {"donation": donation.to_dict(include_contact=False)}

        if name == "get_donation_requests":
            role = (arguments.get("role") or "guest").lower()
            if role not in ("donor", "admin"):
                return {"error": "Authorization denied: donor or admin role required."}
            reqs = DonationRequest.query.filter_by(donation_id=int(arguments["donation_id"])).all()
            return {"requests": [r.to_dict() for r in reqs]}

        if name == "get_platform_statistics":
            role = (arguments.get("role") or "guest").lower()
            if role != "admin":
                return {"error": "Authorization denied: admin role required."}
            return {
                "users": User.query.count(),
                "donations": Donation.query.count(),
                "verified_ngos": Organization.query.filter_by(verification_status="verified").count(),
            }

        if name == "search_food_guidelines":
            return query_rag(arguments.get("question", ""), log_interaction=False)

        return {"error": f"Unknown tool: {name}"}


def handle_request(req: Dict[str, Any], app_override: Optional[Any] = None) -> Dict[str, Any]:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "foodbridge-mcp", "version": "2.0.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        output = _call_tool(params.get("name", ""), params.get("arguments") or {}, app_override=app_override)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"content": [{"type": "text", "text": json.dumps(output, indent=2)}]},
        }
    if req_id is None:
        return {}
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError:
            continue
        response = handle_request(req)
        if response:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
