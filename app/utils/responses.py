from typing import Any, Dict, Optional, Tuple
from flask import jsonify


def ok_response(
    data: Any = None,
    status: int = 200,
    meta: Optional[Dict[str, Any]] = None,
) -> Tuple[Any, int]:
    payload: Dict[str, Any] = {"ok": True, "data": data, "error": None}
    if meta is not None:
        payload["meta"] = meta
    return jsonify(payload), status


def error_response(
    code: str,
    message: str,
    status: int = 400,
    fields: Optional[Dict[str, Any]] = None,
) -> Tuple[Any, int]:
    return (
        jsonify({
            "ok": False,
            "data": None,
            "error": {
                "code": code,
                "message": message,
                "fields": fields or {},
            },
        }),
        status,
    )
