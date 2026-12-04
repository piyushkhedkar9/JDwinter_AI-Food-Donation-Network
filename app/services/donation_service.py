import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple

from app import db
from app.models import (
    Collection,
    Donation,
    DonationRequest,
    Notification,
    Organization,
    StatusHistory,
    User,
)
from app.services.ai_service import categorize_food
from app.services.automation_service import emit_n8n_event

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


def create_donation(donor: User, payload: Dict[str, Any]) -> Tuple[Optional[Donation], Optional[str]]:
    """Validate and publish a new surplus food donation."""
    title = (payload.get("title") or "").strip()
    if not title:
        return None, "Food title is required."

    try:
        quantity = int(payload.get("quantity", 0))
    except (TypeError, ValueError):
        return None, "Quantity must be a valid integer."
    if quantity <= 0:
        return None, "Quantity must be greater than zero."

    servings = payload.get("servings") or quantity
    try:
        servings = int(servings)
    except (TypeError, ValueError):
        return None, "Servings must be a valid integer."
    if servings <= 0:
        return None, "Servings must be greater than zero."

    try:
        expiry_hours = int(payload.get("expiry_hours", 4))
    except (TypeError, ValueError):
        return None, "Expiry hours must be a valid integer."
    if expiry_hours <= 0 or expiry_hours > 168:
        return None, "Expiry hours must be between 1 and 168."

    if not payload.get("donor_safety_confirmed", True):
        return None, "Donor must confirm food suitability declaration before publishing."

    address = (payload.get("address") or donor.address or "").strip()
    if not address:
        return None, "Pickup address is required."

    description = (payload.get("description") or "").strip()
    ai_suggested = (payload.get("ai_suggested_category") or "").strip() or categorize_food(
        title, description
    )
    chosen_category = (payload.get("category") or "").strip() or ai_suggested

    now = datetime.utcnow()
    donation = Donation(
        donor_id=donor.id,
        title=title,
        description=description,
        category=chosen_category,
        ai_suggested_category=ai_suggested,
        ai_confirmed=bool(payload.get("ai_confirmed", True)),
        quantity=quantity,
        unit=(payload.get("unit") or "packets").strip(),
        servings=servings,
        prepared_at=now,
        pickup_deadline=now + timedelta(hours=expiry_hours),
        expiry_hours=expiry_hours,
        storage_note=(payload.get("storage_note") or "Kept covered in clean containers").strip(),
        allergen_info=(payload.get("allergen_info") or "None declared").strip(),
        donor_safety_confirmed=True,
        address=address,
        city=(payload.get("city") or donor.city or "Nagpur").strip(),
        latitude=payload.get("latitude"),
        longitude=payload.get("longitude"),
        status="Available",
    )
    db.session.add(donation)
    db.session.flush()

    db.session.add(
        StatusHistory(
            entity_type="donation",
            entity_id=donation.id,
            old_status="",
            new_status="Available",
            changed_by=donor.id,
            note="Donation published",
        )
    )
    db.session.commit()

    emit_n8n_event("donation.created", donation.to_dict(include_contact=False))
    return donation, None


def request_donation(
    donation_id: int, receiver: User, payload: Dict[str, Any]
) -> Tuple[Optional[DonationRequest], Optional[str]]:
    """Create an NGO/receiver request for an available or requested donation."""
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return None, "Donation not found."
    if donation.is_expired():
        donation.status = "Expired"
        db.session.commit()
        return None, "This donation has expired."
    if donation.status not in ("Available", "Requested"):
        return None, f"Donation is already {donation.status} and cannot accept requests."

    if receiver.role == "ngo" and receiver.organization:
        if receiver.organization.verification_status != "verified":
            return None, "Your NGO profile must be verified by an admin before requesting food."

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

    try:
        eta = int(payload.get("estimated_pickup_minutes", 45))
    except (TypeError, ValueError):
        eta = 45

    req = DonationRequest(
        donation_id=donation.id,
        receiver_id=receiver.id,
        requested_quantity=req_qty,
        estimated_pickup_minutes=max(5, eta),
        message=(payload.get("message") or "").strip(),
        status="Pending",
    )
    db.session.add(req)

    old_status = donation.status
    if donation.status == "Available":
        donation.status = "Requested"
        db.session.add(
            StatusHistory(
                entity_type="donation",
                entity_id=donation.id,
                old_status=old_status,
                new_status="Requested",
                changed_by=receiver.id,
                note=f"Requested by {receiver.full_name}",
            )
        )

    db.session.add(
        Notification(
            user_id=donation.donor_id,
            title="New Food Request",
            message=f"{receiver.full_name} requested {req_qty} {donation.unit} of '{donation.title}'.",
            type="request",
        )
    )
    db.session.commit()

    emit_n8n_event(
        "donation.requested",
        {"donation_id": donation.id, "request_id": req.id, "receiver_id": receiver.id},
    )
    return req, None


def decide_request(
    request_id: int, action: str, actor: User
) -> Tuple[Optional[DonationRequest], Optional[str]]:
    """Accept, reject, or cancel a donation request with single-winner transaction lock."""
    req = db.session.get(DonationRequest, request_id)
    if not req:
        return None, "Request not found."
    donation = db.session.get(Donation, req.donation_id)
    if not donation:
        return None, "Associated donation not found."

    if action == "cancel":
        if req.receiver_id != actor.id and actor.role != "admin":
            return None, "Only the requesting receiver or admin can cancel this request."
        if req.status != "Pending":
            return None, "Only pending requests can be cancelled."
        req.status = "Cancelled"
        db.session.commit()
        return req, None

    if donation.donor_id != actor.id and actor.role != "admin":
        return None, "Only the donation owner or admin can accept or reject requests."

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
        db.session.commit()
        return req, None

    if action == "accept":
        if req.status != "Pending":
            return None, "Request is no longer pending."
        if donation.status not in ("Available", "Requested"):
            return None, f"Donation is already {donation.status}; another request was accepted."

        old_status = donation.status
        pickup_code = secrets.token_hex(3).upper()
        req.status = "Accepted"
        donation.status = "Accepted"
        donation.pickup_code = pickup_code

        # Reject any other pending requests so two NGOs cannot both win one donation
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
                    title="Donation Reserved",
                    message=f"'{donation.title}' was assigned to another receiver.",
                    type="info",
                )
            )

        volunteer = User.query.filter_by(role="volunteer", is_active=True).first()
        collection = Collection(
            donation_id=donation.id,
            request_id=req.id,
            volunteer_id=volunteer.id if volunteer else None,
            pickup_code=pickup_code,
            status="Assigned",
        )
        db.session.add(collection)
        db.session.add(
            StatusHistory(
                entity_type="donation",
                entity_id=donation.id,
                old_status=old_status,
                new_status="Accepted",
                changed_by=actor.id,
                note=f"Accepted request #{req.id}; pickup code {pickup_code}",
            )
        )
        db.session.add(
            Notification(
                user_id=req.receiver_id,
                title="Request Accepted!",
                message=f"Your request for '{donation.title}' was accepted. Pickup code: {pickup_code}",
                type="success",
            )
        )
        db.session.commit()

        emit_n8n_event(
            "request.accepted",
            {
                "donation_id": donation.id,
                "request_id": req.id,
                "pickup_code": pickup_code,
                "receiver_id": req.receiver_id,
            },
        )
        return req, None

    return None, "Invalid action. Expected accept, reject, or cancel."


def update_donation_status(
    donation_id: int, new_status: str, actor: User, pickup_code: str = ""
) -> Tuple[Optional[Donation], Optional[str]]:
    """Advance donation lifecycle with strict transition and role checks."""
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return None, "Donation not found."

    allowed = ALLOWED_DONATION_TRANSITIONS.get(donation.status, set())
    if new_status not in allowed:
        return None, f"Invalid transition from '{donation.status}' to '{new_status}'."

    if new_status == "Cancelled" and donation.donor_id != actor.id and actor.role != "admin":
        return None, "Only the donor or admin can cancel this donation."

    if new_status in ("Collected", "Completed") and actor.role not in ("ngo", "volunteer", "admin", "donor"):
        return None, "Unauthorized role for collection confirmation."

    if new_status == "Collected" and donation.pickup_code and pickup_code:
        if pickup_code.strip().upper() != donation.pickup_code.upper():
            return None, "Invalid pickup confirmation code."

    old_status = donation.status
    donation.status = new_status

    if donation.collection:
        if new_status == "Pickup Scheduled":
            donation.collection.status = "On the Way"
        elif new_status == "Collected":
            donation.collection.status = "Collected"
            donation.collection.collected_at = datetime.utcnow()
        elif new_status == "Completed":
            donation.collection.status = "Delivered"
            donation.collection.completed_at = datetime.utcnow()

    db.session.add(
        StatusHistory(
            entity_type="donation",
            entity_id=donation.id,
            old_status=old_status,
            new_status=new_status,
            changed_by=actor.id,
            note=f"Updated to {new_status}",
        )
    )
    db.session.commit()

    emit_n8n_event(
        "donation.status_updated",
        {"donation_id": donation.id, "old_status": old_status, "new_status": new_status},
    )
    return donation, None


def seed_demo_data() -> None:
    """Populate fictional sample accounts and donations once on an empty database."""
    if User.query.first() is not None:
        return

    donor = User(
        full_name="GreenLeaf Catering (Demo Donor)",
        email="donor@foodbridge.demo",
        phone="+91-9800000001",
        role="donor",
        address="Dharampeth, Nagpur",
        city="Nagpur",
    )
    donor.set_password("demo1234")

    ngo1_user = User(
        full_name="Asha Community Kitchen",
        email="ngo@foodbridge.demo",
        phone="+91-9800000002",
        role="ngo",
        address="Sitabuldi, Nagpur",
        city="Nagpur",
    )
    ngo1_user.set_password("demo1234")

    ngo2_user = User(
        full_name="Seva Shelter Home",
        email="seva@foodbridge.demo",
        phone="+91-9800000003",
        role="ngo",
        address="Civil Lines, Nagpur",
        city="Nagpur",
    )
    ngo2_user.set_password("demo1234")

    volunteer = User(
        full_name="Rohan Volunteer",
        email="volunteer@foodbridge.demo",
        phone="+91-9800000004",
        role="volunteer",
        address="Ramdaspeth, Nagpur",
        city="Nagpur",
    )
    volunteer.set_password("demo1234")

    admin = User(
        full_name="FoodBridge Admin",
        email="admin@foodbridge.demo",
        phone="+91-9800000005",
        role="admin",
        address="Nagpur HQ",
        city="Nagpur",
    )
    admin.set_password("admin1234")

    db.session.add_all([donor, ngo1_user, ngo2_user, volunteer, admin])
    db.session.flush()

    db.session.add_all([
        Organization(
            user_id=ngo1_user.id,
            organization_name="Asha Community Kitchen",
            address="Sitabuldi Main Road, Nagpur",
            city="Nagpur",
            latitude=21.1458,
            longitude=79.0882,
            food_needs="Cooked Meals, Bakery, Fruits",
            capacity_servings=80,
            verification_status="verified",
            contact_person="Meera Deshmukh",
        ),
        Organization(
            user_id=ngo2_user.id,
            organization_name="Seva Shelter Home",
            address="Civil Lines, Nagpur",
            city="Nagpur",
            latitude=21.1539,
            longitude=79.0715,
            food_needs="Cooked Meals, Vegetables, Packaged Food",
            capacity_servings=45,
            verification_status="verified",
            contact_person="Anil Joshi",
        ),
    ])

    now = datetime.utcnow()
    d1 = Donation(
        donor_id=donor.id,
        title="Vegetarian Biryani & Dal Meal Packets (Sample)",
        description="Freshly cooked event surplus packed in sealed food-grade containers.",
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
        allergen_info="Contains ghee (dairy)",
        donor_safety_confirmed=True,
        address="Dharampeth, Nagpur",
        city="Nagpur",
        latitude=21.1425,
        longitude=79.0607,
        status="Available",
    )
    d2 = Donation(
        donor_id=donor.id,
        title="Whole Wheat Bread Loaves & Buns (Sample)",
        description="Unsold morning bakery batch packed in clean bags.",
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
        donor_safety_confirmed=True,
        address="Sadar, Nagpur",
        city="Nagpur",
        latitude=21.1591,
        longitude=79.0820,
        status="Available",
    )
    db.session.add_all([d1, d2])
    db.session.commit()
