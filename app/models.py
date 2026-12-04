from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from werkzeug.security import check_password_hash, generate_password_hash

from app import db


class User(db.Model):
    """Platform account supporting donor, ngo, volunteer, and admin roles."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), default="")
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(30), nullable=False, default="donor")
    address = db.Column(db.String(250), default="")
    city = db.Column(db.String(100), default="Nagpur")
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    organization = db.relationship("Organization", backref="user", uselist=False)
    donations = db.relationship("Donation", backref="donor", lazy=True)

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def to_dict(self, include_private: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "full_name": self.full_name,
            "role": self.role,
            "city": self.city,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
        }
        if include_private:
            data["email"] = self.email
            data["phone"] = self.phone
            data["address"] = self.address
        if self.organization:
            data["organization"] = self.organization.to_dict(include_private=include_private)
        return data


class Organization(db.Model):
    """Verified NGO / food receiver organization profile."""

    __tablename__ = "organizations"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    organization_name = db.Column(db.String(160), nullable=False)
    address = db.Column(db.String(250), nullable=False)
    city = db.Column(db.String(100), default="Nagpur")
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    food_needs = db.Column(db.String(250), default="Cooked Meals, Bakery, Fruits")
    capacity_servings = db.Column(db.Integer, default=50, nullable=False)
    verification_status = db.Column(db.String(30), default="pending", nullable=False)
    contact_person = db.Column(db.String(120), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self, include_private: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "user_id": self.user_id,
            "organization_name": self.organization_name,
            "city": self.city,
            "address": self.address if include_private else self.city,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "food_needs": self.food_needs,
            "capacity_servings": self.capacity_servings,
            "verification_status": self.verification_status,
            "contact_person": self.contact_person if include_private else "",
        }
        return data


class Donation(db.Model):
    """Surplus food donation listing published by a donor."""

    __tablename__ = "donations"

    id = db.Column(db.Integer, primary_key=True)
    donor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, default="")
    category = db.Column(db.String(80), nullable=False)
    ai_suggested_category = db.Column(db.String(80), default="")
    ai_confirmed = db.Column(db.Boolean, default=False, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit = db.Column(db.String(40), default="packets", nullable=False)
    servings = db.Column(db.Integer, nullable=False)
    prepared_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    pickup_deadline = db.Column(db.DateTime, nullable=False)
    expiry_hours = db.Column(db.Integer, nullable=False, default=4)
    storage_note = db.Column(db.String(250), default="Kept covered in clean containers")
    allergen_info = db.Column(db.String(200), default="None declared")
    donor_safety_confirmed = db.Column(db.Boolean, default=True, nullable=False)
    address = db.Column(db.String(250), nullable=False)
    city = db.Column(db.String(100), default="Nagpur")
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    pickup_code = db.Column(db.String(12), default="")
    status = db.Column(db.String(30), default="Available", nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    requests = db.relationship("DonationRequest", backref="donation", lazy=True)

    def is_expired(self, now: Optional[datetime] = None) -> bool:
        ref = now or datetime.utcnow()
        return self.pickup_deadline < ref and self.status in ("Available", "Requested")

    def hours_remaining(self, now: Optional[datetime] = None) -> float:
        ref = now or datetime.utcnow()
        delta = self.pickup_deadline - ref
        return round(max(delta.total_seconds() / 3600.0, 0.0), 2)

    def to_dict(self, include_contact: bool = False) -> Dict[str, Any]:
        return {
            "id": self.id,
            "donor_id": self.donor_id,
            "donor_name": self.donor.full_name if self.donor else "Donor",
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "ai_suggested_category": self.ai_suggested_category,
            "ai_confirmed": self.ai_confirmed,
            "quantity": self.quantity,
            "unit": self.unit,
            "servings": self.servings,
            "prepared_at": self.prepared_at.isoformat(),
            "pickup_deadline": self.pickup_deadline.isoformat(),
            "expiry_hours": self.expiry_hours,
            "hours_remaining": self.hours_remaining(),
            "storage_note": self.storage_note,
            "allergen_info": self.allergen_info,
            "donor_safety_confirmed": self.donor_safety_confirmed,
            "address": self.address if include_contact else self.city,
            "city": self.city,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "pickup_code": self.pickup_code if include_contact else "",
            "status": self.status,
            "request_count": len(self.requests),
            "created_at": self.created_at.isoformat(),
        }


class DonationRequest(db.Model):
    """Receiver / NGO request for a food donation."""

    __tablename__ = "requests"

    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donations.id"), nullable=False, index=True)
    receiver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    requested_quantity = db.Column(db.Integer, nullable=False)
    estimated_pickup_minutes = db.Column(db.Integer, default=45, nullable=False)
    message = db.Column(db.String(300), default="")
    status = db.Column(db.String(30), default="Pending", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    receiver = db.relationship("User", foreign_keys=[receiver_id])

    def to_dict(self) -> Dict[str, Any]:
        org_name = (
            self.receiver.organization.organization_name
            if self.receiver and self.receiver.organization
            else (self.receiver.full_name if self.receiver else "NGO")
        )
        return {
            "id": self.id,
            "donation_id": self.donation_id,
            "donation_title": self.donation.title if self.donation else "",
            "donation_status": self.donation.status if self.donation else "",
            "receiver_id": self.receiver_id,
            "receiver_name": org_name,
            "requested_quantity": self.requested_quantity,
            "estimated_pickup_minutes": self.estimated_pickup_minutes,
            "message": self.message,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class Collection(db.Model):
    """Pickup and handover tracking record for an accepted donation."""

    __tablename__ = "collections"

    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donations.id"), unique=True, nullable=False)
    request_id = db.Column(db.Integer, db.ForeignKey("requests.id"), nullable=False)
    volunteer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    pickup_code = db.Column(db.String(12), nullable=False)
    status = db.Column(db.String(30), default="Assigned", nullable=False)
    scheduled_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    collected_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)

    donation = db.relationship("Donation", backref=db.backref("collection", uselist=False))
    volunteer = db.relationship("User", foreign_keys=[volunteer_id])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "donation_id": self.donation_id,
            "donation_title": self.donation.title if self.donation else "",
            "request_id": self.request_id,
            "volunteer_id": self.volunteer_id,
            "volunteer_name": self.volunteer.full_name if self.volunteer else "Unassigned",
            "pickup_code": self.pickup_code,
            "status": self.status,
            "scheduled_at": self.scheduled_at.isoformat(),
            "collected_at": self.collected_at.isoformat() if self.collected_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class Notification(db.Model):
    """In-app notifications for donors, NGOs, volunteers, and admins."""

    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.String(400), nullable=False)
    type = db.Column(db.String(40), default="info", nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "message": self.message,
            "type": self.type,
            "is_read": self.is_read,
            "created_at": self.created_at.isoformat(),
        }


class StatusHistory(db.Model):
    """Audit trail for donation and request status transitions."""

    __tablename__ = "status_history"

    id = db.Column(db.Integer, primary_key=True)
    entity_type = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    old_status = db.Column(db.String(40), default="")
    new_status = db.Column(db.String(40), nullable=False)
    changed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    note = db.Column(db.String(250), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class WorkflowEvent(db.Model):
    """Audit log of outbound and inbound n8n automation webhook events."""

    __tablename__ = "workflow_events"

    id = db.Column(db.Integer, primary_key=True)
    event_type = db.Column(db.String(80), nullable=False)
    payload_json = db.Column(db.Text, nullable=False)
    target_url = db.Column(db.String(250), default="")
    delivery_status = db.Column(db.String(40), default="queued_local", nullable=False)
    response_code = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "event_type": self.event_type,
            "payload_json": self.payload_json,
            "target_url": self.target_url,
            "delivery_status": self.delivery_status,
            "response_code": self.response_code,
            "created_at": self.created_at.isoformat(),
        }


def default_deadline(hours: int = 4) -> datetime:
    return datetime.utcnow() + timedelta(hours=max(1, hours))
