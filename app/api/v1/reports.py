import csv
import io
from flask import Blueprint, Response, g, request

from app import db
from app.models import Complaint, DistributionRecord, Donation, Review
from app.services.donation_service import log_audit
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required

reports_bp = Blueprint("api_v1_reports", __name__)


def _build_minimal_pdf(title: str, lines: list) -> bytes:
    """Generate a valid single-page PDF document without external binary dependencies."""
    escaped_lines = [
        f"({line.replace('(', '[').replace(')', ']')}) Tj T*"
        for line in ([title, ""] + lines[:38])
    ]
    stream_content = "BT /F1 11 Tf 48 760 Td 15 TL " + " ".join(escaped_lines) + " ET"
    objs = [
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_content)} >> stream\n{stream_content}\nendstream endobj\n",
        "5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    pdf = "%PDF-1.4\n"
    offsets = []
    for obj in objs:
        offsets.append(len(pdf.encode("latin-1")))
        pdf += obj
    xref_pos = len(pdf.encode("latin-1"))
    pdf += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n"
    for off in offsets:
        pdf += f"{off:010d} 00000 n \n"
    pdf += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    return pdf.encode("latin-1")


@reports_bp.route("/reviews", methods=["GET", "POST"])
@auth_required()
def manage_reviews():
    if request.method == "GET":
        rows = Review.query.order_by(Review.created_at.desc()).limit(30).all()
        return ok_response([r.to_dict() for r in rows])

    payload = request.get_json(silent=True) or {}
    donation_id = int(payload.get("donation_id") or 0)
    to_user_id = int(payload.get("to_user_id") or 0)
    rating = int(payload.get("rating") or 5)
    if not donation_id or not to_user_id or not (1 <= rating <= 5):
        return error_response("VALIDATION_ERROR", "Valid donation_id, to_user_id, and rating (1-5) required.", 400)
    r = Review(
        donation_id=donation_id,
        from_user_id=g.current_user.id,
        to_user_id=to_user_id,
        rating=rating,
        comment=(payload.get("comment") or "").strip(),
    )
    db.session.add(r)
    db.session.commit()
    return ok_response(r.to_dict(), 201)


@reports_bp.route("/complaints", methods=["GET", "POST"])
@auth_required()
def manage_complaints():
    if request.method == "GET":
        q = Complaint.query.order_by(Complaint.created_at.desc())
        if g.current_user.role != "admin":
            q = q.filter_by(reporter_id=g.current_user.id)
        return ok_response([c.to_dict() for c in q.all()])

    payload = request.get_json(silent=True) or {}
    reason = (payload.get("reason") or "").strip()
    if len(reason) < 5:
        return error_response("VALIDATION_ERROR", "Please provide a descriptive complaint reason.", 400)
    c = Complaint(
        reporter_id=g.current_user.id,
        target_type=(payload.get("target_type") or "donation").strip(),
        target_id=int(payload.get("target_id") or 0),
        reason=reason,
    )
    db.session.add(c)
    db.session.commit()
    return ok_response(c.to_dict(), 201)


@reports_bp.route("/admin/complaints/<int:complaint_id>", methods=["PATCH"])
@auth_required("admin")
def resolve_complaint(complaint_id: int):
    c = db.session.get(Complaint, complaint_id)
    if not c:
        return error_response("NOT_FOUND", "Complaint not found.", 404)
    payload = request.get_json(silent=True) or {}
    c.status = (payload.get("status") or "Resolved").strip()
    c.resolution_note = (payload.get("resolution_note") or "").strip()
    log_audit(g.current_user.id, "complaint_updated", "complaint", c.id, "", c.status, c.resolution_note)
    db.session.commit()
    return ok_response(c.to_dict())


@reports_bp.route("/reports/donor-monthly", methods=["GET"])
@auth_required("donor", "admin")
def donor_monthly_report():
    fmt = (request.args.get("format") or "csv").strip().lower()
    q = Donation.query.order_by(Donation.created_at.desc())
    if g.current_user.role == "donor":
        q = q.filter_by(donor_id=g.current_user.id)
    rows = q.all()

    if fmt == "pdf":
        lines = [f"#{d.id} | {d.title} | {d.category} | {d.servings} servings | {d.status}" for d in rows]
        pdf_bytes = _build_minimal_pdf("FoodBridge Donor Monthly Report", lines or ["No donations recorded."])
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": "attachment; filename=donor_monthly_report.pdf"},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Title", "Category", "Quantity", "Unit", "Servings", "Status", "Created"])
    for d in rows:
        writer.writerow([d.id, d.title, d.category, d.quantity, d.unit, d.servings, d.status, d.created_at.isoformat()])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=donor_monthly_report.csv"},
    )


@reports_bp.route("/reports/ngo-distribution", methods=["GET"])
@auth_required("ngo", "admin")
def ngo_distribution_report():
    fmt = (request.args.get("format") or "csv").strip().lower()
    q = DistributionRecord.query.order_by(DistributionRecord.distributed_at.desc())
    if g.current_user.role == "ngo":
        q = q.filter_by(ngo_user_id=g.current_user.id)
    rows = q.all()

    if fmt == "pdf":
        lines = [f"#{r.id} | Donation #{r.donation_id} | Served: {r.beneficiaries_served} | {r.distribution_location}" for r in rows]
        pdf_bytes = _build_minimal_pdf("FoodBridge NGO Distribution Report", lines or ["No distributions recorded."])
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": "attachment; filename=ngo_distribution_report.pdf"},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Donation ID", "Beneficiaries Served", "Location", "Notes", "Distributed At"])
    for r in rows:
        writer.writerow([r.id, r.donation_id, r.beneficiaries_served, r.distribution_location, r.notes, r.distributed_at.isoformat()])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=ngo_distribution_report.csv"},
    )
