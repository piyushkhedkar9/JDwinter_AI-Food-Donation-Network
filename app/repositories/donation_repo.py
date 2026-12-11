import math
from typing import List, Optional
from sqlalchemy import update

from app import db
from app.models import Donation, DonationRequest, PickupAssignment


class DonationRepository:
    @staticmethod
    def get_by_id(donation_id: int) -> Optional[Donation]:
        return db.session.get(Donation, donation_id)

    @staticmethod
    def query_filtered(
        donor_id: Optional[int] = None,
        category: str = "",
        status: str = "",
        lat: Optional[float] = None,
        lng: Optional[float] = None,
        radius_km: Optional[float] = None,
    ):
        q = Donation.query.order_by(Donation.created_at.desc())
        if donor_id is not None:
            q = q.filter_by(donor_id=donor_id)
        if category:
            q = q.filter_by(category=category)
        if status:
            q = q.filter_by(status=status)

        # Bounding-box prefilter before exact Haversine calculation
        if lat is not None and lng is not None and radius_km is not None and radius_km > 0:
            lat_delta = radius_km / 111.0
            cos_lat = max(math.cos(math.radians(lat)), 0.01)
            lng_delta = radius_km / (111.0 * cos_lat)
            q = q.filter(
                Donation.latitude.isnot(None),
                Donation.longitude.isnot(None),
                Donation.latitude >= lat - lat_delta,
                Donation.latitude <= lat + lat_delta,
                Donation.longitude >= lng - lng_delta,
                Donation.longitude <= lng + lng_delta,
            )
        return q.all()

    @staticmethod
    def atomic_accept_donation(donation_id: int, pickup_code: str) -> bool:
        """Race-safe atomic UPDATE ensuring only one NGO request can claim a donation."""
        stmt = (
            update(Donation)
            .where(Donation.id == donation_id, Donation.status.in_(["Available", "Requested"]))
            .values(status="Accepted", pickup_code=pickup_code)
        )
        res = db.session.execute(stmt)
        return res.rowcount == 1

    @staticmethod
    def atomic_claim_pickup(assignment_id: int, volunteer_id: int) -> bool:
        """Race-safe atomic UPDATE ensuring only one volunteer can claim an unassigned pickup."""
        stmt = (
            update(PickupAssignment)
            .where(PickupAssignment.id == assignment_id, PickupAssignment.volunteer_id.is_(None))
            .values(volunteer_id=volunteer_id)
        )
        res = db.session.execute(stmt)
        return res.rowcount == 1

    @staticmethod
    def get_accepted_request(donation_id: int, user_id: int) -> Optional[DonationRequest]:
        return DonationRequest.query.filter_by(
            donation_id=donation_id, receiver_id=user_id, status="Accepted"
        ).first()
