import csv
import hmac
import hashlib
import io
from datetime import datetime
from flask import Blueprint, Response, current_app, request

from app import db
from app.models import AIInteractionHistory, AIUsageLog, WorkflowEvent
from app.services.automation_service import process_n8n_inbound_action
from app.services.openclaw_service import run_openclaw_assistant
from app.services.rag_service import query_rag, suggest_donation_ai_metadata
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required, current_authenticated_user

ai_bp = Blueprint("api_v1_ai", __name__)


@ai_bp.route("/ai/suggest-category", methods=["POST"])
def suggest_category():
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    if not title:
        return error_response("VALIDATION_ERROR", "Food title is required.", 400)
    user = current_authenticated_user()
    res = suggest_donation_ai_metadata(
        title=title,
        description=payload.get("description") or "",
        storage_note=payload.get("storage_note") or "",
        user_id=user.id if user else None,
    )
    return ok_response(res)


@ai_bp.route("/ai/rag-query", methods=["POST"])
def rag_query():
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    if not question:
        return error_response("VALIDATION_ERROR", "Question is required.", 400)
    user = current_authenticated_user()
    res = query_rag(
        question=question,
        top_k=int(payload.get("top_k") or 3),
        category_filter=payload.get("category_filter"),
        doc_type_filter=payload.get("doc_type_filter"),
        user_id=user.id if user else None,
    )
    return ok_response(res)


@ai_bp.route("/ai/openclaw", methods=["POST"])
def openclaw_query():
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    if not question:
        return error_response("VALIDATION_ERROR", "Prompt is required.", 400)
    res = run_openclaw_assistant(question, user=current_authenticated_user())
    return ok_response(res)


@ai_bp.route("/ai/usage-logs", methods=["GET", "POST"])
def usage_logs():
    if request.method == "GET":
        tool = (request.args.get("tool") or "").strip()
        q_str = (request.args.get("q") or "").strip().lower()
        fmt = (request.args.get("format") or "json").strip().lower()
        query = AIUsageLog.query.order_by(AIUsageLog.timestamp.desc())
        if tool:
            query = query.filter(AIUsageLog.tool_name.ilike(f"%{tool}%"))
        rows = [
            r for r in query.all()
            if not q_str or q_str in f"{r.tool_name} {r.task_performed} {r.prompt_used} {r.where_used}".lower()
        ]
        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["ID", "Tool", "Timestamp", "Task", "Prompt", "Output", "Files", "Validation", "Decision", "Tests"])
            for r in rows:
                writer.writerow([r.id, r.tool_name, r.timestamp.isoformat(), r.task_performed, r.prompt_used, r.ai_output, r.files_affected, r.validation_performed, r.decision_reason, r.test_results])
            return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=ai_usage_logs.csv"})
        return ok_response([r.to_dict() for r in rows])

    user = current_authenticated_user()
    if not user or user.role != "admin":
        return error_response("FORBIDDEN", "Admin authentication required.", 403)
    payload = request.get_json(silent=True) or {}
    if not payload.get("tool_name") or not payload.get("task_performed"):
        return error_response("VALIDATION_ERROR", "tool_name and task_performed are required.", 400)
    entry = AIUsageLog(
        tool_name=payload["tool_name"].strip(),
        task_performed=payload["task_performed"].strip(),
        prompt_used=(payload.get("prompt_used") or "").strip(),
        ai_output=(payload.get("ai_output") or "").strip(),
        files_affected=(payload.get("files_affected") or "").strip(),
        developer_changes=(payload.get("developer_changes") or "").strip(),
        validation_performed=(payload.get("validation_performed") or "").strip(),
        where_used=(payload.get("where_used") or "").strip(),
        decision_reason=(payload.get("decision_reason") or "").strip(),
        test_results=(payload.get("test_results") or "Passed").strip(),
        developer_notes=(payload.get("developer_notes") or "").strip(),
    )
    db.session.add(entry)
    db.session.commit()
    return ok_response(entry.to_dict(), 201)


@ai_bp.route("/ai/interactions", methods=["GET"])
@auth_required("admin")
def ai_interactions():
    rows = AIInteractionHistory.query.order_by(AIInteractionHistory.created_at.desc()).limit(30).all()
    return ok_response([r.to_dict() for r in rows])


@ai_bp.route("/automation/events", methods=["GET"])
def automation_events():
    events = WorkflowEvent.query.order_by(WorkflowEvent.created_at.desc()).limit(25).all()
    return ok_response([e.to_dict() for e in events])


@ai_bp.route("/webhooks/n8n", methods=["POST"])
def n8n_inbound():
    secret = (current_app.config.get("N8N_WEBHOOK_SECRET") or "").strip()
    if not secret:
        return error_response("CONFIG_ERROR", "N8N_WEBHOOK_SECRET is not configured.", 500)

    raw_body = request.get_data() or b""
    sig_header = request.headers.get("X-FoodBridge-Signature", "")
    secret_header = request.headers.get("X-FoodBridge-Secret", "")
    expected_hmac = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

    is_valid = (
        (sig_header and hmac.compare_digest(sig_header, expected_hmac))
        or (secret_header and hmac.compare_digest(secret_header, secret))
    )
    if not is_valid:
        return error_response("INVALID_SIGNATURE", "Invalid n8n webhook signature or secret.", 403)

    payload = request.get_json(silent=True) or {}
    action = (payload.get("action") or "expire_overdue_donations").strip()
    return ok_response(process_n8n_inbound_action(action, payload.get("data") or {}))
