"""FoodBridge MCP (Model Context Protocol) stdio server for AI agents (e.g., OpenClaw)."""

import json
import sys
from typing import Any, Dict

from app import create_app
from app.models import Donation, Organization
from app.services.ai_service import query_rag_assistant, suggest_food_metadata
from app.services.matching_service import match_ngos

flask_app = create_app()

TOOLS = [
    {
        "name": "list_available_donations",
        "description": "List active surplus food donations from the FoodBridge database.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "Optional food category filter"},
                "city": {"type": "string", "description": "Optional city filter"},
            },
        },
    },
    {
        "name": "match_ngos_for_donation",
        "description": "Rank verified NGOs for a given donation ID using FoodBridge smart matching.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "donation_id": {"type": "integer", "description": "Donation ID to match"},
            },
            "required": ["donation_id"],
        },
    },
    {
        "name": "rag_food_safety_query",
        "description": "Query FoodBridge RAG knowledge base and live DB for safety, policy, or listing answers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "Natural-language question"},
            },
            "required": ["question"],
        },
    },
    {
        "name": "suggest_food_category",
        "description": "Suggest food category, shelf-life hours, and storage guidance from a food title/description.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["title"],
        },
    },
]


def _call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    with flask_app.app_context():
        if name == "list_available_donations":
            query = Donation.query.filter(Donation.status.in_(["Available", "Requested"]))
            if arguments.get("category"):
                query = query.filter_by(category=arguments["category"])
            if arguments.get("city"):
                query = query.filter(Donation.city.ilike(f"%{arguments['city']}%"))
            items = [d.to_dict(include_contact=False) for d in query.all()]
            return {"count": len(items), "donations": items}

        if name == "match_ngos_for_donation":
            donation_id = int(arguments["donation_id"])
            donation = Donation.query.get(donation_id)
            if not donation:
                return {"error": f"Donation {donation_id} not found"}
            ngos = Organization.query.filter_by(verification_status="verified").all()
            return {
                "donation": donation.to_dict(include_contact=False),
                "matches": match_ngos(donation, ngos),
            }

        if name == "rag_food_safety_query":
            return query_rag_assistant(arguments.get("question", ""))

        if name == "suggest_food_category":
            return suggest_food_metadata(
                arguments.get("title", ""), arguments.get("description", "")
            )

        return {"error": f"Unknown tool: {name}"}


def handle_request(req: Dict[str, Any]) -> Dict[str, Any]:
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
                "serverInfo": {"name": "foodbridge-mcp", "version": "1.0.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        output = _call_tool(tool_name, arguments)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
            },
        }
    if req_id is None:
        return {}
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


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
