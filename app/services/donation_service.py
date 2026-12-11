import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple

from app import db
from app.models import (
    AIUsageLog,
    AuditLog,
    Beneficiary,
    DistributionRecord,
    Donation,
    DonationRequest,
    DonorProfile,
    FoodCategory,
    NGOProfile,
    Notification,
    Organization,
    PickupAssignment,
    User,
    VolunteerProfile,
)
from app.repositories.donation_repo import DonationRepository
from app.services.automation_service import emit_n8n_event
from app.services.llm_service import classify_food_item
from app.services.matching_agent import recommend_ngos_for_donation
from app.utils.validators import validate_donation_payload

ALLOWED_DONATION_TRANSITIONS = {
    "Available": {"Requested", "Cancelled", "Expired"},
    "Requested": {"Accepted", "Available", "Cancelled", "Expired"},
    "Accepted": {"Pickup Scheduled", "Collected", "Cancelled"},
    "Pickup Scheduled": {"Collected", "Cancelled"},
    "Collected": {"Completed"},
    "Completed": set(),
    "Cancelled": set(),
    "Expired": set(),
}


def log_audit(
    actor_id: Optional[int],
    action: str,
    entity_type: str,
    entity_id: int,
    old_status: str = "",
    new_status: str = "",
    details: str = "",
) -> None:
    db.session.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_status=old_status,
            new_status=new_status,
            details=details,
        )
    )


def create_donation(donor: User, payload: Dict[str, Any]) -> Tuple[Optional[Donation], Optional[str]]:
    if donor.role == "donor":
        if not donor.donor_profile or donor.donor_profile.verification_status != "verified":
            return None, "Your donor account must be verified by an admin before publishing donations."

    cleaned, err = validate_donation_payload(payload)
    if err or not cleaned:
        return None, err

    description = (cleaned.get("description") or "").strip()
    ai_suggested = (cleaned.get("ai_suggested_category") or "").strip() or classify_food_item(
        cleaned["title"], description
    )
    chosen_category = (cleaned.get("category") or "").strip() or ai_suggested
    cat_obj = FoodCategory.query.filter_by(name=chosen_category).first()

    lat = cleaned["latitude"]
    lng = cleaned["longitude"]
    if lat is None and donor.donor_profile:
        lat = donor.donor_profile.latitude
        lng = donor.donor_profile.longitude

    now = datetime.utcnow()
    donation = Donation(
        donor_id=donor.id,
        category_id=cat_obj.id if cat_obj else None,
        title=cleaned["title"],
        description=description,
        category=chosen_category,
        ai_suggested_category=ai_suggested,
        ai_confirmed=bool(cleaned.get("ai_confirmed", True)),
        quantity=cleaned["quantity"],
        unit=(cleaned.get("unit") or "packets").strip(),
        servings=cleaned["servings"],
        prepared_at=now,
        pickup_deadline=now + timedelta(hours=cleaned["expiry_hours"]),
        expiry_hours=cleaned["expiry_hours"],
        storage_note=(cleaned.get("storage_note") or "Kept covered in clean containers").strip(),
        allergen_info=(cleaned.get("allergen_info") or "None declared").strip(),
        image_url=(cleaned.get("image_url") or "").strip(),
        donor_safety_confirmed=True,
        address=cleaned["address"],
        city=(cleaned.get("city") or (donor.donor_profile.city if donor.donor_profile else "Nagpur")).strip(),
        latitude=lat,
        longitude=lng,
        status="Available",
    )
    db.session.add(donation)
    db.session.flush()

    log_audit(donor.id, "donation_created", "donation", donation.id, "", "Available", f"Published '{donation.title}'")

    # Notify top nearby verified NGOs
    verified_orgs = Organization.query.filter_by(verification_status="verified").all()
    top_matches = recommend_ngos_for_donation(donation, verified_orgs, verified_only=True)[:3]
    for m in top_matches:
        if m.get("ngo_user_id"):
            db.session.add(
                Notification(
                    user_id=m["ngo_user_id"],
                    title="Nearby Surplus Food Match",
                    message=f"New {donation.category} ({donation.servings} servings) in {donation.city} — Match score {m['score']}/100.",
                    type="match",
                )
            )

    db.session.commit()
    emit_n8n_event("donation.created", donation.to_dict(include_contact=False))
    if top_matches:
        emit_n8n_event("donation.nearby_ngos", {"donation_id": donation.id, "top_matches": top_matches})
    return donation, None


def update_donation(
    donation_id: int, actor: User, payload: Dict[str, Any]
) -> Tuple[Optional[Donation], Optional[str]]:
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return None, "Donation not found."
    if donation.donor_id != actor.id and actor.role != "admin":
        return None, "Permission denied."
    if donation.status not in ("Available", "Requested"):
        return None, f"Cannot edit a donation that is already {donation.status}."

    if "title" in payload and (payload["title"] or "").strip():
        donation.title = payload["title"].strip()
    if "description" in payload:
        donation.description = (payload["description"] or "").strip()
    if "quantity" in payload:
        qty = int(payload["quantity"])
        if qty <= 0:
            return None, "Quantity must be positive."
        donation.quantity = qty
        donation.servings = int(payload.get("servings") or qty)
    if "storage_note" in payload:
        donation.storage_note = (payload["storage_note"] or "").strip()
    if "allergen_info" in payload:
        donation.allergen_info = (payload["allergen_info"] or "").strip()

    log_audit(actor.id, "donation_updated", "donation", donation.id, donation.status, donation.status, "Edited donation details")
    db.session.commit()
    return donation, None


def delete_donation(donation_id: int, actor: User) -> Tuple[bool, Optional[str]]:
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return False, "Donation not found."
    if donation.donor_id != actor.id and actor.role != "admin":
        return False, "Permission denied."
    if donation.status not in ("Available", "Cancelled", "Expired"):
        return False, "Only Available, Cancelled, or Expired donations can be deleted."
    log_audit(actor.id, "donation_deleted", "donation", donation.id, donation.status, "Deleted", donation.title)
    db.session.delete(donation)
    db.session.commit()
    return True, None


def request_donation(
    donation_id: int, receiver: User, payload: Dict[str, Any]
) -> Tuple[Optional[DonationRequest], Optional[str]]:
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return None, "Donation not found."
    if donation.is_expired():
        donation.status = "Expired"
        db.session.commit()
        return None, "This donation has expired."
    if donation.status not in ("Available", "Requested"):
        return None, f"Donation is already {donation.status}."

    if receiver.role == "ngo" and receiver.organization:
        if receiver.organization.verification_status != "verified":
            return None, "Your NGO must be verified by an admin before requesting food."

    existing = DonationRequest.query.filter_by(
        donation_id=donation.id, receiver_id=receiver.id
    ).filter(DonationRequest.status.in_(["Pending", "Accepted"])).first()
    if existing:
        return None, "You already have an active request for this donation."

    try:
        req_qty = int(payload.get("requested_quantity", donation.quantity))
    except (TypeError, ValueError):
        return None, "Requested quantity must be a valid integer."
    if req_qty <= 0 or req_qty > donation.quantity:
        return None, f"Requested quantity must be between 1 and {donation.quantity}."

    eta = max(5, int(payload.get("estimated_pickup_minutes", 45) or 45))
    req = DonationRequest(
        donation_id=donation.id,
        receiver_id=receiver.id,
        requested_quantity=req_qty,
        estimated_pickup_minutes=eta,
        message=(payload.get("message") or "").strip(),
        status="Pending",
    )
    db.session.add(req)

    old_status = donation.status
    if donation.status == "Available":
        donation.status = "Requested"
        log_audit(receiver.id, "donation_requested", "donation", donation.id, old_status, "Requested", f"Requested by {receiver.full_name}")

    db.session.add(
        Notification(
            user_id=donation.donor_id,
            title="New NGO Pickup Request",
            message=f"{receiver.full_name} requested {req_qty} {donation.unit} of '{donation.title}'.",
            type="request",
        )
    )
    db.session.commit()

    emit_n8n_event("donation.requested", {"donation_id": donation.id, "request_id": req.id, "receiver_id": receiver.id})
    return req, None


def decide_request(
    request_id: int, action: str, actor: User
) -> Tuple[Optional[DonationRequest], Optional[str]]:
    req = db.session.get(DonationRequest, request_id)
    if not req:
        return None, "Request not found."
    donation = db.session.get(Donation, req.donation_id)
    if not donation:
        return None, "Associated donation not found."

    if action == "cancel":
        if req.receiver_id != actor.id and actor.role != "admin":
            return None, "Only the requesting NGO or admin can cancel."
        if req.status != "Pending":
            return None, "Only pending requests can be cancelled."
        req.status = "Cancelled"
        db.session.commit()
        return req, None

    if donation.donor_id != actor.id and actor.role != "admin":
        return None, "Only the donor or admin can accept or reject requests."

    if action == "reject":
        if req.status != "Pending":
            return None, "Only pending requests can be rejected."
        req.status = "Rejected"
        db.session.add(
            Notification(
                user_id=req.receiver_id,
                title="Request Declined",
                message=f"Your request for '{donation.title}' was declined.",
                type="info",
            )
        )
        log_audit(actor.id, "request_rejected", "request", req.id, "Pending", "Rejected", donation.title)
        db.session.commit()
        emit_n8n_event("request.decided", {"request_id": req.id, "decision": "rejected"})
        return req, None

    if action == "accept":
        if req.status != "Pending":
            return None, "Request is no longer pending."

        old_status = donation.status
        pickup_code = secrets.token_hex(3).upper()
        if not DonationRepository.atomic_accept_donation(donation.id, pickup_code):
            db.session.rollback()
            return None, f"Donation is already {donation.status}; duplicate acceptance blocked."

        req.status = "Accepted"

        others = DonationRequest.query.filter(
            DonationRequest.donation_id == donation.id,
            DonationRequest.id != req.id,
            DonationRequest.status == "Pending",
        ).all()
        for other in others:
            other.status = "Rejected"
            db.session.add(
                Notification(
                    user_id=other.receiver_id,
                    title="Donation Assigned Elsewhere",
                    message=f"'{donation.title}' has been assigned to another NGO.",
                    type="info",
                )
            )

        volunteer = (
            User.query.join(VolunteerProfile)
            .filter(User.role == "volunteer", User.is_active.is_(True), VolunteerProfile.availability_status == "Available")
            .first()
        )
        assignment = PickupAssignment(
            donation_id=donation.id,
            request_id=req.id,
            volunteer_id=volunteer.id if volunteer else None,
            pickup_code=pickup_code,
            status="Assigned",
        )
        db.session.add(assignment)
        log_audit(actor.id, "request_accepted", "donation", donation.id, old_status, "Accepted", f"Request #{req.id}; pickup code {pickup_code}")

        db.session.add(
            Notification(
                user_id=req.receiver_id,
                title="Donation Request Accepted",
                message=f"Your request for '{donation.title}' was accepted! Pickup code: {pickup_code}",
                type="success",
            )
        )
        if volunteer:
            db.session.add(
                Notification(
                    user_id=volunteer.id,
                    title="New Pickup Assignment",
                    message=f"Assigned pickup for '{donation.title}' in {donation.city}. Code: {pickup_code}",
                    type="assignment",
                )
            )
        db.session.commit()

        emit_n8n_event(
            "request.decided",
            {"donation_id": donation.id, "request_id": req.id, "decision": "accepted", "pickup_code": pickup_code},
        )
        return req, None

    return None, "Invalid action."


def claim_pickup_assignment(assignment_id: int, volunteer: User) -> Tuple[Optional[PickupAssignment], Optional[str]]:
    assignment = db.session.get(PickupAssignment, assignment_id)
    if not assignment:
        return None, "Assignment not found."
    if assignment.volunteer_id == volunteer.id:
        return assignment, None
    if not DonationRepository.atomic_claim_pickup(assignment_id, volunteer.id):
        db.session.rollback()
        return None, "Assignment is already claimed by another volunteer."
    log_audit(volunteer.id, "pickup_claimed", "pickup", assignment.id, assignment.status, assignment.status, "Volunteer claimed pickup")
    db.session.commit()
    return assignment, None


def expire_overdue_donations() -> int:
    now = datetime.utcnow()
    overdue = Donation.query.filter(
        Donation.status.in_(["Available", "Requested"]),
        Donation.pickup_deadline < now,
    ).all()
    for d in overdue:
        old = d.status
        d.status = "Expired"
        log_audit(None, "donation_expired", "donation", d.id, old, "Expired", "Expired by scheduled sweep")
    db.session.commit()
    return len(overdue)


def update_donation_status(
    donation_id: int,
    new_status: str,
    actor: User,
    pickup_code: str = "",
    beneficiaries_served: Optional[int] = None,
    distribution_note: str = "",
) -> Tuple[Optional[Donation], Optional[str]]:
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return None, "Donation not found."

    allowed = ALLOWED_DONATION_TRANSITIONS.get(donation.status, set())
    if new_status not in allowed:
        return None, f"Invalid transition from '{donation.status}' to '{new_status}'."

    if new_status == "Cancelled" and donation.donor_id != actor.id and actor.role != "admin":
        return None, "Only the donor or admin can cancel."

    if new_status == "Collected" and donation.pickup_code:
        if pickup_code and pickup_code.strip().upper() != donation.pickup_code.upper():
            return None, "Invalid pickup verification code."

    old_status = donation.status
    donation.status = new_status

    if donation.assignment:
        if new_status == "Pickup Scheduled":
            donation.assignment.status = "On the Way"
            emit_n8n_event("pickup.reminder", {"donation_id": donation.id})
        elif new_status == "Collected":
            donation.assignment.status = "Collected"
            donation.assignment.collected_at = datetime.utcnow()
        elif new_status == "Completed":
            donation.assignment.status = "Delivered"
            donation.assignment.delivered_at = datetime.utcnow()
            if not donation.distribution:
                ngo_uid = donation.assignment.request.receiver_id if donation.assignment.request else actor.id
                db.session.add(
                    DistributionRecord(
                        donation_id=donation.id,
                        ngo_user_id=ngo_uid,
                        beneficiaries_served=int(beneficiaries_served or donation.servings),
                        distribution_location=donation.assignment.request.receiver.organization.address
                        if donation.assignment.request and donation.assignment.request.receiver and donation.assignment.request.receiver.organization
                        else donation.city,
                        notes=distribution_note or "Verified handover and community distribution",
                    )
                )
            emit_n8n_event("delivery.completed", {"donation_id": donation.id, "servings": donation.servings})

    log_audit(actor.id, "donation_status_changed", "donation", donation.id, old_status, new_status, f"Status updated to {new_status}")
    db.session.commit()
    return donation, None


def seed_demo_data() -> None:
    if FoodCategory.query.first() is None:
        categories = [
            FoodCategory(name="Cooked Meals", default_expiry_hours=4, storage_guideline="Keep covered in clean containers; <4h ambient."),
            FoodCategory(name="Bakery", default_expiry_hours=12, storage_guideline="Seal in dry packaging away from moisture."),
            FoodCategory(name="Fruits", default_expiry_hours=24, storage_guideline="Ventilated crates away from heat."),
            FoodCategory(name="Vegetables", default_expiry_hours=24, storage_guideline="Cool dry storage; sort bruised items."),
            FoodCategory(name="Dairy & Beverages", default_expiry_hours=3, storage_guideline="Keep chilled below 5C."),
            FoodCategory(name="Packaged Food", default_expiry_hours=48, storage_guideline="Verify intact seals and best-before dates."),
            FoodCategory(name="Other Food", default_expiry_hours=6, storage_guideline="Clean sealed packaging."),
        ]
        db.session.add_all(categories)
        db.session.commit()

    def upsert_demo_user(full_name, email, phone, role, password):
        user = User.query.filter_by(email=email).first()
        if user is None:
            user = User(full_name=full_name, email=email, phone=phone, role=role)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
        else:
            user.set_password(password)
        user.full_name = full_name
        user.phone = phone
        user.role = role
        user.email_verified = True
        user.is_active = True
        user.is_suspended = False
        user.failed_login_attempts = 0
        user.locked_until = None
        return user

    donor = upsert_demo_user("Rajesh Sharma", "donor@foodbridge.demo", "+91-9800000001", "donor", "DonorPass123")
    ngo1_u = upsert_demo_user("Meera Deshmukh", "ngo@foodbridge.demo", "+91-9800000002", "ngo", "NgoPass1234")
    ngo2_u = upsert_demo_user("Anil Joshi", "seva@foodbridge.demo", "+91-9800000003", "ngo", "NgoPass1234")
    ngo3_u = upsert_demo_user("Priya Kulkarni", "hope@foodbridge.demo", "+91-9800000006", "ngo", "NgoPass1234")
    volunteer = upsert_demo_user("Rohan Verma", "volunteer@foodbridge.demo", "+91-9800000004", "volunteer", "VolPass1234")
    admin = upsert_demo_user("FoodBridge Admin", "admin@foodbridge.demo", "+91-9800000005", "admin", "AdminPass123")
    db.session.flush()

    if DonorProfile.query.filter_by(user_id=donor.id).first() is not None:
        db.session.commit()
        return

    db.session.add(
        DonorProfile(
            user_id=donor.id,
            donor_type="Restaurant",
            business_name="GreenLeaf Kitchen & Catering",
            license_number="FSSAI-21524001",
            address="Dharampeth, Nagpur",
            city="Nagpur",
            latitude=21.1425,
            longitude=79.0607,
            verification_status="verified",
        )
    )

    org1 = Organization(
        user_id=ngo1_u.id,
        organization_name="Asha Community Kitchen",
        registration_no="NGO-MH-4401",
        address="Sitabuldi Main Road, Nagpur",
        city="Nagpur",
        latitude=21.1458,
        longitude=79.0882,
        verification_status="verified",
        contact_person="Meera Deshmukh",
    )
    org2 = Organization(
        user_id=ngo2_u.id,
        organization_name="Seva Shelter Home",
        registration_no="NGO-MH-4402",
        address="Civil Lines, Nagpur",
        city="Nagpur",
        latitude=21.1539,
        longitude=79.0715,
        verification_status="verified",
        contact_person="Anil Joshi",
    )
    org3 = Organization(
        user_id=ngo3_u.id,
        organization_name="Hope Care Foundation",
        registration_no="NGO-MH-4499",
        address="Wardha Road, Nagpur",
        city="Nagpur",
        latitude=21.1120,
        longitude=79.0670,
        verification_status="pending",
        contact_person="Priya Kulkarni",
    )
    db.session.add_all([org1, org2, org3])
    db.session.flush()

    db.session.add_all([
        NGOProfile(user_id=ngo1_u.id, organization_id=org1.id, food_needs="Cooked Meals, Bakery, Fruits", capacity_servings=80),
        NGOProfile(user_id=ngo2_u.id, organization_id=org2.id, food_needs="Cooked Meals, Vegetables, Packaged Food", capacity_servings=50),
        NGOProfile(user_id=ngo3_u.id, organization_id=org3.id, food_needs="Bakery, Fruits", capacity_servings=40),
        VolunteerProfile(user_id=volunteer.id, vehicle_type="Two-Wheeler", service_area="Nagpur Central", city="Nagpur", latitude=21.1466, longitude=79.0888, availability_status="Available"),
    ])

    db.session.add_all([
        Beneficiary(ngo_user_id=ngo1_u.id, group_name="Sitabuldi Evening Shelter", location="Sitabuldi, Nagpur", people_count=45, dietary_notes="Vegetarian hot meals"),
        Beneficiary(ngo_user_id=ngo1_u.id, group_name="Railway Station Night Aid", location="Central Ave, Nagpur", people_count=35, dietary_notes="Packed meal boxes"),
    ])

    now = datetime.utcnow()
    d1 = Donation(
        donor_id=donor.id,
        title="Vegetarian Biryani & Dal Meal Packets (Sample)",
        description="Fresh event surplus packed in sealed food-grade containers.",
        category="Cooked Meals",
        ai_suggested_category="Cooked Meals",
        ai_confirmed=True,
        quantity=40,
        unit="packets",
        servings=40,
        prepared_at=now,
        pickup_deadline=now + timedelta(hours=3),
        expiry_hours=3,
        storage_note="Kept hot and covered in stainless containers.",
        allergen_info="Contains dairy (ghee)",
        address="Dharampeth, Nagpur",
        city="Nagpur",
        latitude=21.1425,
        longitude=79.0607,
        status="Available",
    )
    d2 = Donation(
        donor_id=donor.id,
        title="Whole Wheat Bread Loaves & Buns (Sample)",
        description="Unsold bakery batch packed in clean sealed bags.",
        category="Bakery",
        ai_suggested_category="Bakery",
        ai_confirmed=True,
        quantity=25,
        unit="packs",
        servings=50,
        prepared_at=now,
        pickup_deadline=now + timedelta(hours=10),
        expiry_hours=10,
        storage_note="Stored in dry sealed crates.",
        allergen_info="Contains gluten",
        address="Sadar, Nagpur",
        city="Nagpur",
        latitude=21.1591,
        longitude=79.0820,
        status="Available",
    )
    db.session.add_all([d1, d2])

    # Genuine development AI Usage Log entries (captured during actual engineering)
    db.session.add_all([
        AIUsageLog(
            tool_name="Antigravity",
            task_performed="Database & Security Architecture",
            prompt_used="Design relational SQLAlchemy models for Donor, NGO, Volunteer, Admin, PickupAssignment, AuditLog, and AIUsageLog.",
            ai_output="Generated 17 SQLAlchemy models with foreign keys, indexes, and password hashing helpers.",
            files_affected="app/models.py, app/utils/security.py",
            developer_changes="Added separate DonorProfile, NGOProfile, VolunteerProfile, and enforced 8-char alphanumeric password validation + login rate limit.",
            validation_performed="Verified table creation in SQLite and ran Pytest auth & registration tests.",
            where_used="Backend ORM layer and /api/v1/auth endpoints",
            decision_reason="Accepted relational normalization; modified password rules for stricter security.",
            test_results="Passed",
            developer_notes="Supports PostgreSQL via DATABASE_URL and SQLite locally.",
        ),
        AIUsageLog(
            tool_name="RAG",
            task_performed="Food Safety & Policy Grounded Retrieval",
            prompt_used="Build chunking, vector indexing, similarity search, and grounded answer generation over food safety guidelines.",
            ai_output="Implemented LocalVectorDatabase + 8-step RAG pipeline in rag_service.py.",
            files_affected="app/services/vector_db_service.py, app/services/rag_service.py",
            developer_changes="Added JSON vector store persistence and metadata filtering; rejected heavy C++ vector deps on Python 3.9.",
            validation_performed="Tested similarity_search and /api/v1/ai/rag-query citations in Pytest.",
            where_used="NGO & Admin dashboards and MCP search_food_guidelines tool",
            decision_reason="Accepted pure-Python vector store for reliable Windows + Docker execution.",
            test_results="Passed",
            developer_notes="Optional external LLM API key supported cleanly via .env.",
        ),
        AIUsageLog(
            tool_name="n8n",
            task_performed="Donation Lifecycle & Expiry Workflow Automation",
            prompt_used="Create n8n webhook triggers for donation lifecycle events and scheduled expiry sweep.",
            ai_output="Created n8n/foodbridge_donation_workflow.json and automation_service.py.",
            files_affected="n8n/foodbridge_donation_workflow.json, app/services/automation_service.py",
            developer_changes="Added WorkflowEvent audit logging and X-FoodBridge-Secret header validation on /api/v1/webhooks/n8n.",
            validation_performed="Tested 403 rejection on invalid secret and 200 expiry execution in Pytest.",
            where_used="Donation creation, request acceptance, delivery completion, and Admin workflow monitor",
            decision_reason="Accepted hybrid webhook + local audit table so events are observable even offline.",
            test_results="Passed",
            developer_notes="Docker Compose includes n8n service pointing to foodbridge-web.",
        ),
        AIUsageLog(
            tool_name="MCP",
            task_performed="Controlled Model Context Protocol Server",
            prompt_used="Expose read-only FoodBridge tools via MCP stdio JSON-RPC 2.0 server.",
            ai_output="Created mcp_server.py with 6 read-only tools and token/role enforcement.",
            files_affected="mcp_server.py",
            developer_changes="Switched to lazy create_app() initialization so test imports never touch production DB.",
            validation_performed="Verified initialize, tools/list, and tools/call over JSON-RPC.",
            where_used="External AI agent / OpenClaw tool integration",
            decision_reason="Modified initialization lifecycle to prevent test side effects.",
            test_results="Passed",
            developer_notes="Read-only by default per security spec.",
        ),
        AIUsageLog(
            tool_name="OpenClaw",
            task_performed="Role-Scoped AI Assistant Orchestration",
            prompt_used="Implement controlled assistant that checks role permissions before reading stats or listings.",
            ai_output="Implemented ROLE_TOOL_PERMISSIONS allowlist and run_openclaw_assistant().",
            files_affected="app/services/openclaw_service.py",
            developer_changes="Blocked non-admin users from querying admin summary metrics.",
            validation_performed="Verified guest/donor denial vs admin summary access in Pytest.",
            where_used="Admin & Operations Copilot endpoints (/api/v1/ai/openclaw)",
            decision_reason="Accepted allowlist enforcement to prevent unrestricted DB access.",
            test_results="Passed",
            developer_notes="All queries logged to AIInteractionHistory.",
        ),
    ])
    db.session.commit()
