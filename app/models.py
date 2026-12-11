from datetime import datetime
from typing import Any, Dict, Optional

from werkzeug.security import check_password_hash, generate_password_hash

from app import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), default="")
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(30), nullable=False, default="donor", index=True)
    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    failed_login_attempts = db.Column(db.Integer, default=0, nullable=False)
    locked_until = db.Column(db.DateTime, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_suspended = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    donor_profile = db.relationship("DonorProfile", backref="user", uselist=False, cascade="all, delete-orphan")
    ngo_profile = db.relationship("NGOProfile", backref="user", uselist=False, cascade="all, delete-orphan")
    volunteer_profile = db.relationship("VolunteerProfile", backref="user", uselist=False, cascade="all, delete-orphan")
    organization = db.relationship("Organization", backref="user", uselist=False, cascade="all, delete-orphan")
    donations = db.relationship("Donation", backref="donor", lazy=True)
    refresh_tokens = db.relationship("RefreshToken", backref="user", lazy=True, cascade="all, delete-orphan")
    email_tokens = db.relationship("EmailToken", backref="user", lazy=True, cascade="all, delete-orphan")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password, method="scrypt")

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def is_locked(self, now: Optional[datetime] = None) -> bool:
        ref = now or datetime.utcnow()
        return bool(self.locked_until and self.locked_until > ref)

    def to_dict(self, include_private: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "full_name": self.full_name,
            "role": self.role,
            "email_verified": self.email_verified,
            "is_active": self.is_active,
            "is_suspended": self.is_suspended,
            "created_at": self.created_at.isoformat(),
        }
        if include_private:
            data["email"] = self.email
            data["phone"] = self.phone
        if self.donor_profile:
            data["donor_profile"] = self.donor_profile.to_dict(include_private=include_private)
        if self.ngo_profile:
            data["ngo_profile"] = self.ngo_profile.to_dict(include_private=include_private)
        if self.volunteer_profile:
            data["volunteer_profile"] = self.volunteer_profile.to_dict(include_private=include_private)
        if self.organization:
            data["organization"] = self.organization.to_dict(include_private=include_private)
        return data


class RefreshToken(db.Model):
    __tablename__ = "refresh_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    family_id = db.Column(db.String(64), nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    revoked_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class EmailToken(db.Model):
    __tablename__ = "email_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    purpose = db.Column(db.String(30), nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class OutboxEmail(db.Model):
    __tablename__ = "outbox"

    id = db.Column(db.Integer, primary_key=True)
    recipient = db.Column(db.String(150), nullable=False, index=True)
    subject = db.Column(db.String(200), nullable=False)
    body_text = db.Column(db.Text, nullable=False)
    body_html = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "recipient": self.recipient,
            "subject": self.subject,
            "body_text": self.body_text,
            "body_html": self.body_html,
            "created_at": self.created_at.isoformat(),
        }


class DonorProfile(db.Model):
    __tablename__ = "donor_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    donor_type = db.Column(db.String(50), default="Restaurant", nullable=False)
    business_name = db.Column(db.String(160), default="")
    license_number = db.Column(db.String(80), default="")
    address = db.Column(db.String(250), default="")
    city = db.Column(db.String(100), default="Nagpur")
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    verification_status = db.Column(db.String(30), default="pending", nullable=False, index=True)
    verification_note = db.Column(db.String(250), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self, include_private: bool = False) -> Dict[str, Any]:
        lat = self.latitude if include_private or self.latitude is None else round(self.latitude, 2)
        lng = self.longitude if include_private or self.longitude is None else round(self.longitude, 2)
        return {
            "id": self.id,
            "user_id": self.user_id,
            "donor_type": self.donor_type,
            "business_name": self.business_name,
            "license_number": self.license_number if include_private else "",
            "address": self.address if include_private else self.city,
            "city": self.city,
            "latitude": lat,
            "longitude": lng,
            "verification_status": self.verification_status,
            "verification_note": self.verification_note if include_private else "",
        }


class Organization(db.Model):
    __tablename__ = "organizations"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    organization_name = db.Column(db.String(160), nullable=False)
    registration_no = db.Column(db.String(80), default="")
    address = db.Column(db.String(250), nullable=False)
    city = db.Column(db.String(100), default="Nagpur")
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    verification_status = db.Column(db.String(30), default="pending", nullable=False, index=True)
    verification_note = db.Column(db.String(250), default="")
    contact_person = db.Column(db.String(120), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self, include_private: bool = False) -> Dict[str, Any]:
        lat = self.latitude if include_private or self.latitude is None else round(self.latitude, 2)
        lng = self.longitude if include_private or self.longitude is None else round(self.longitude, 2)
        return {
            "id": self.id,
            "user_id": self.user_id,
            "organization_name": self.organization_name,
            "registration_no": self.registration_no if include_private else "",
            "address": self.address if include_private else self.city,
            "city": self.city,
            "latitude": lat,
            "longitude": lng,
            "verification_status": self.verification_status,
            "verification_note": self.verification_note if include_private else "",
            "contact_person": self.contact_person if include_private else "",
        }


class NGOProfile(db.Model):
    __tablename__ = "ngo_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=True)
    food_needs = db.Column(db.String(250), default="Cooked Meals, Bakery, Fruits")
    capacity_servings = db.Column(db.Integer, default=60, nullable=False)
    operating_hours = db.Column(db.String(100), default="08:00 - 22:00")
    storage_available = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self, include_private: bool = False) -> Dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "organization_id": self.organization_id,
            "food_needs": self.food_needs,
            "capacity_servings": self.capacity_servings,
            "operating_hours": self.operating_hours,
            "storage_available": self.storage_available,
        }


class VolunteerProfile(db.Model):
    __tablename__ = "volunteer_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    vehicle_type = db.Column(db.String(60), default="Two-Wheeler")
    service_area = db.Column(db.String(150), default="Nagpur Central")
    city = db.Column(db.String(100), default="Nagpur")
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    availability_status = db.Column(db.String(30), default="Available", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self, include_private: bool = False) -> Dict[str, Any]:
        lat = self.latitude if include_private or self.latitude is None else round(self.latitude, 2)
        lng = self.longitude if include_private or self.longitude is None else round(self.longitude, 2)
        return {
            "id": self.id,
            "user_id": self.user_id,
            "vehicle_type": self.vehicle_type,
            "service_area": self.service_area,
            "city": self.city,
            "latitude": lat,
            "longitude": lng,
            "availability_status": self.availability_status,
        }


class FoodCategory(db.Model):
    __tablename__ = "food_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    default_expiry_hours = db.Column(db.Integer, default=4, nullable=False)
    storage_guideline = db.Column(db.String(250), default="")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "default_expiry_hours": self.default_expiry_hours,
            "storage_guideline": self.storage_guideline,
        }


class Donation(db.Model):
    __tablename__ = "donations"

    id = db.Column(db.Integer, primary_key=True)
    donor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("food_categories.id"), nullable=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, default="")
    category = db.Column(db.String(80), nullable=False, index=True)
    ai_suggested_category = db.Column(db.String(80), default="")
    ai_confirmed = db.Column(db.Boolean, default=True, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit = db.Column(db.String(40), default="packets", nullable=False)
    servings = db.Column(db.Integer, nullable=False)
    prepared_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    pickup_deadline = db.Column(db.DateTime, nullable=False, index=True)
    expiry_hours = db.Column(db.Integer, nullable=False, default=4)
    storage_note = db.Column(db.String(250), default="Kept covered in clean containers")
    allergen_info = db.Column(db.String(200), default="None declared")
    image_url = db.Column(db.String(300), default="")
    donor_safety_confirmed = db.Column(db.Boolean, default=True, nullable=False)
    address = db.Column(db.String(250), nullable=False)
    city = db.Column(db.String(100), default="Nagpur", index=True)
    latitude = db.Column(db.Float, nullable=True, index=True)
    longitude = db.Column(db.Float, nullable=True, index=True)
    pickup_code = db.Column(db.String(12), default="")
    status = db.Column(db.String(30), default="Available", nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    requests = db.relationship("DonationRequest", backref="donation", lazy=True, cascade="all, delete-orphan")
    assignment = db.relationship("PickupAssignment", backref="donation", uselist=False, cascade="all, delete-orphan")

    def is_expired(self, now: Optional[datetime] = None) -> bool:
        ref = now or datetime.utcnow()
        return self.pickup_deadline < ref and self.status in ("Available", "Requested")

    def hours_remaining(self, now: Optional[datetime] = None) -> float:
        ref = now or datetime.utcnow()
        delta = self.pickup_deadline - ref
        return round(max(delta.total_seconds() / 3600.0, 0.0), 2)

    def to_dict(self, include_contact: bool = False) -> Dict[str, Any]:
        donor_label = (
            self.donor.donor_profile.business_name
            if self.donor and self.donor.donor_profile and self.donor.donor_profile.business_name
            else (self.donor.full_name if self.donor else "Donor")
        )
        lat = self.latitude if include_contact or self.latitude is None else round(self.latitude, 2)
        lng = self.longitude if include_contact or self.longitude is None else round(self.longitude, 2)
        return {
            "id": self.id,
            "donor_id": self.donor_id,
            "donor_name": donor_label,
            "donor_type": self.donor.donor_profile.donor_type if self.donor and self.donor.donor_profile else "Restaurant",
            "donor_phone": (self.donor.phone if self.donor else "") if include_contact else "",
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
            "image_url": self.image_url,
            "donor_safety_confirmed": self.donor_safety_confirmed,
            "address": self.address if include_contact else self.city,
            "city": self.city,
            "latitude": lat,
            "longitude": lng,
            "pickup_code": self.pickup_code if include_contact else "",
            "status": self.status,
            "request_count": len(self.requests),
            "created_at": self.created_at.isoformat(),
        }


class DonationRequest(db.Model):
    __tablename__ = "donation_requests"

    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donations.id"), nullable=False, index=True)
    receiver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    requested_quantity = db.Column(db.Integer, nullable=False)
    estimated_pickup_minutes = db.Column(db.Integer, default=45, nullable=False)
    message = db.Column(db.String(300), default="")
    status = db.Column(db.String(30), default="Pending", nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    receiver = db.relationship("User", foreign_keys=[receiver_id])

    def to_dict(self, include_pickup_details: bool = False) -> Dict[str, Any]:
        org_name = (
            self.receiver.organization.organization_name
            if self.receiver and self.receiver.organization
            else (self.receiver.full_name if self.receiver else "NGO")
        )
        data: Dict[str, Any] = {
            "id": self.id,
            "donation_id": self.donation_id,
            "donation_title": self.donation.title if self.donation else "",
            "donation_category": self.donation.category if self.donation else "",
            "donation_status": self.donation.status if self.donation else "",
            "donation_city": self.donation.city if self.donation else "",
            "receiver_id": self.receiver_id,
            "receiver_name": org_name,
            "requested_quantity": self.requested_quantity,
            "estimated_pickup_minutes": self.estimated_pickup_minutes,
            "message": self.message,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
        if include_pickup_details and self.status == "Accepted" and self.donation:
            data["pickup_code"] = self.donation.pickup_code
            data["pickup_address"] = self.donation.address
            data["donor_phone"] = self.donation.donor.phone if self.donation.donor else ""
        return data


class PickupAssignment(db.Model):
    __tablename__ = "pickup_assignments"

    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donations.id"), unique=True, nullable=False)
    request_id = db.Column(db.Integer, db.ForeignKey("donation_requests.id"), nullable=False)
    volunteer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    pickup_code = db.Column(db.String(12), nullable=False)
    status = db.Column(db.String(30), default="Assigned", nullable=False, index=True)
    scheduled_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    collected_at = db.Column(db.DateTime, nullable=True)
    delivered_at = db.Column(db.DateTime, nullable=True)

    request = db.relationship("DonationRequest", foreign_keys=[request_id])
    volunteer = db.relationship("User", foreign_keys=[volunteer_id])

    def to_dict(self) -> Dict[str, Any]:
        ngo_name = "NGO"
        ngo_address = ""
        ngo_lat = None
        ngo_lng = None
        if self.request and self.request.receiver and self.request.receiver.organization:
            org = self.request.receiver.organization
            ngo_name = org.organization_name
            ngo_address = org.address
            ngo_lat = org.latitude
            ngo_lng = org.longitude
        return {
            "id": self.id,
            "donation_id": self.donation_id,
            "donation_title": self.donation.title if self.donation else "",
            "donation_status": self.donation.status if self.donation else "",
            "pickup_address": self.donation.address if self.donation else "",
            "pickup_lat": self.donation.latitude if self.donation else None,
            "pickup_lng": self.donation.longitude if self.donation else None,
            "donor_phone": self.donation.donor.phone if self.donation and self.donation.donor else "",
            "ngo_name": ngo_name,
            "ngo_address": ngo_address,
            "ngo_lat": ngo_lat,
            "ngo_lng": ngo_lng,
            "request_id": self.request_id,
            "volunteer_id": self.volunteer_id,
            "volunteer_name": self.volunteer.full_name if self.volunteer else "Unassigned",
            "pickup_code": self.pickup_code,
            "status": self.status,
            "scheduled_at": self.scheduled_at.isoformat(),
            "collected_at": self.collected_at.isoformat() if self.collected_at else None,
            "delivered_at": self.delivered_at.isoformat() if self.delivered_at else None,
        }


class DistributionRecord(db.Model):
    __tablename__ = "distribution_records"

    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donations.id"), unique=True, nullable=False)
    ngo_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    beneficiaries_served = db.Column(db.Integer, nullable=False, default=0)
    distribution_location = db.Column(db.String(200), default="")
    notes = db.Column(db.String(300), default="")
    distributed_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    donation = db.relationship("Donation", backref=db.backref("distribution", uselist=False))
    ngo_user = db.relationship("User", foreign_keys=[ngo_user_id])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "donation_id": self.donation_id,
            "donation_title": self.donation.title if self.donation else "",
            "ngo_user_id": self.ngo_user_id,
            "beneficiaries_served": self.beneficiaries_served,
            "distribution_location": self.distribution_location,
            "notes": self.notes,
            "distributed_at": self.distributed_at.isoformat(),
        }


class Beneficiary(db.Model):
    __tablename__ = "beneficiaries"

    id = db.Column(db.Integer, primary_key=True)
    ngo_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    group_name = db.Column(db.String(150), nullable=False)
    location = db.Column(db.String(200), nullable=False)
    people_count = db.Column(db.Integer, nullable=False, default=10)
    dietary_notes = db.Column(db.String(200), default="Vegetarian / General")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "ngo_user_id": self.ngo_user_id,
            "group_name": self.group_name,
            "location": self.location,
            "people_count": self.people_count,
            "dietary_notes": self.dietary_notes,
            "created_at": self.created_at.isoformat(),
        }


class Notification(db.Model):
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


class Review(db.Model):
    __tablename__ = "reviews"

    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donations.id"), nullable=False)
    from_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    to_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(300), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    from_user = db.relationship("User", foreign_keys=[from_user_id])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "donation_id": self.donation_id,
            "from_user_name": self.from_user.full_name if self.from_user else "User",
            "to_user_id": self.to_user_id,
            "rating": self.rating,
            "comment": self.comment,
            "created_at": self.created_at.isoformat(),
        }


class Complaint(db.Model):
    __tablename__ = "complaints"

    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    target_type = db.Column(db.String(30), nullable=False)
    target_id = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(350), nullable=False)
    status = db.Column(db.String(30), default="Open", nullable=False, index=True)
    resolution_note = db.Column(db.String(300), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    reporter = db.relationship("User", foreign_keys=[reporter_id])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "reporter_id": self.reporter_id,
            "reporter_name": self.reporter.full_name if self.reporter else "User",
            "target_type": self.target_type,
            "target_id": self.target_id,
            "reason": self.reason,
            "status": self.status,
            "resolution_note": self.resolution_note,
            "created_at": self.created_at.isoformat(),
        }


class AIUsageLog(db.Model):
    __tablename__ = "ai_usage_logs"

    id = db.Column(db.Integer, primary_key=True)
    tool_name = db.Column(db.String(80), nullable=False, index=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    task_performed = db.Column(db.String(160), nullable=False)
    prompt_used = db.Column(db.Text, nullable=False)
    ai_output = db.Column(db.Text, nullable=False)
    files_affected = db.Column(db.String(300), default="")
    developer_changes = db.Column(db.Text, default="")
    validation_performed = db.Column(db.Text, default="")
    where_used = db.Column(db.String(200), default="")
    decision_reason = db.Column(db.Text, default="")
    test_results = db.Column(db.String(200), default="")
    developer_notes = db.Column(db.Text, default="")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "tool_name": self.tool_name,
            "timestamp": self.timestamp.isoformat(),
            "task_performed": self.task_performed,
            "prompt_used": self.prompt_used,
            "ai_output": self.ai_output,
            "files_affected": self.files_affected,
            "developer_changes": self.developer_changes,
            "validation_performed": self.validation_performed,
            "where_used": self.where_used,
            "decision_reason": self.decision_reason,
            "test_results": self.test_results,
            "developer_notes": self.developer_notes,
        }


class AIInteractionHistory(db.Model):
    __tablename__ = "ai_interaction_history"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    feature_name = db.Column(db.String(80), nullable=False, index=True)
    query_text = db.Column(db.Text, nullable=False)
    response_text = db.Column(db.Text, nullable=False)
    sources_json = db.Column(db.Text, default="[]")
    model_mode = db.Column(db.String(60), default="local")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "feature_name": self.feature_name,
            "query_text": self.query_text,
            "response_text": self.response_text,
            "sources_json": self.sources_json,
            "model_mode": self.model_mode,
            "created_at": self.created_at.isoformat(),
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action = db.Column(db.String(80), nullable=False, index=True)
    entity_type = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    old_status = db.Column(db.String(40), default="")
    new_status = db.Column(db.String(40), default="")
    details = db.Column(db.String(300), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    actor = db.relationship("User", foreign_keys=[actor_id])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "actor_id": self.actor_id,
            "actor_name": self.actor.full_name if self.actor else "System",
            "action": self.action,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "old_status": self.old_status,
            "new_status": self.new_status,
            "details": self.details,
            "created_at": self.created_at.isoformat(),
        }


class WorkflowEvent(db.Model):
    __tablename__ = "workflow_events"

    id = db.Column(db.Integer, primary_key=True)
    event_type = db.Column(db.String(80), nullable=False, index=True)
    workflow_name = db.Column(db.String(120), default="foodbridge-automation")
    payload_json = db.Column(db.Text, nullable=False)
    target_url = db.Column(db.String(250), default="")
    delivery_status = db.Column(db.String(40), default="queued_local", nullable=False)
    response_code = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "event_type": self.event_type,
            "workflow_name": self.workflow_name,
            "payload_json": self.payload_json,
            "target_url": self.target_url,
            "delivery_status": self.delivery_status,
            "response_code": self.response_code,
            "created_at": self.created_at.isoformat(),
        }
