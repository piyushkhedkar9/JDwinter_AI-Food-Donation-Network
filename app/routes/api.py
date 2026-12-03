from flask import Blueprint, jsonify

api = Blueprint("api", __name__)


@api.route("/health")
def health():
    return jsonify({
        "project": "AI Food Donation Network",
        "status": "Running Successfully",
        "version": "1.0",
    })
