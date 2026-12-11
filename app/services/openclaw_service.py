from app.services.tool_gateway_service import ROLE_TOOL_PERMISSIONS, run_tool_gateway

run_openclaw_assistant = run_tool_gateway

__all__ = ["ROLE_TOOL_PERMISSIONS", "run_tool_gateway", "run_openclaw_assistant"]
