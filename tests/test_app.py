import hashlib
import hmac
import io
import json
import os
import re
import tempfile
import pytest
from flask_migrate import upgrade as alembic_upgrade
from PIL import Image

from app import create_app, db
from app.models import OutboxEmail, User
from app.services.donation_service import seed_demo_data
from config import validate_production_config
from mcp_server import handle_request as mcp_handle_request


@pytest.fixture
def client():
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    vec_fd, vec_path = tempfile.mkstemp(suffix=".json")
    os.close(vec_fd)
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "SECRET_KEY": "pytest-secret-key-at-least-32-chars-long",
            "VECTOR_DB_PATH": vec_path,
            "N8N_WEBHOOK_URL": "",
            "N8N_WEBHOOK_SECRET": "pytest-n8n-secret-16",
            "RATELIMIT_ENABLED": False,
        }
    )
    with app.app_context():
        alembic_upgrade()

    with app.test_client() as test_client:
        yield test_client, app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()
    os.close(db_fd)
    for path in (db_path, vec_path):
        if os.path.exists(path):
            os.unlink(path)


def _extract_last_token(app, recipient: str) -> str:
    with app.app_context():
        mail = OutboxEmail.query.filter_by(recipient=recipient).order_by(OutboxEmail.id.desc()).first()
        assert mail is not None
        m = re.search(r"token=([A-Za-z0-9_-]+)", mail.body_text)
        assert m is not None
        return m.group(1)


def _register_and_verify(c, app, email, role, name="Test User", lat=21.1425, lng=79.0607):
    resp = c.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPass123",
            "role": role,
            "phone": "+91-9800000010",
            "address": "14 Dharampeth Main Rd, Nagpur",
            "city": "Nagpur",
            "latitude": lat,
            "longitude": lng,
            "organization_name": name,
            "food_needs": "Cooked Meals, Bakery",
            "capacity_servings": 80,
        },
    )
    assert resp.status_code == 201, resp.get_json()
    assert resp.get_json()["ok"] is True
    token = _extract_last_token(app, email)
    v = c.post("/api/v1/auth/verify-email", json={"token": token})
    assert v.status_code == 200
    login = c.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass123"})
    assert login.status_code == 200, login.get_json()
    return login.get_json()["data"]["token"]


def _make_admin(c, app):
    with app.app_context():
        admin = User(full_name="Admin", email="admin@test.local", role="admin", email_verified=True)
        admin.set_password("AdminPass1234")
        db.session.add(admin)
        db.session.commit()
    r = c.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": "AdminPass1234"})
    assert r.status_code == 200
    return r.get_json()["data"]["token"]


def test_production_config_fails_on_weak_secrets():
    with pytest.raises(RuntimeError):
        validate_production_config({"ENV": "production", "SECRET_KEY": "short", "N8N_WEBHOOK_SECRET": "x"})
    with pytest.raises(RuntimeError):
        validate_production_config({"ENV": "production", "SECRET_KEY": "foodbridge-dev-secret-change-in-prod", "N8N_WEBHOOK_SECRET": "valid-n8n-secret-123"})


def test_openapi_swagger_health_and_security_headers(client):
    c, _ = client
    for route in (
        "/",
        "/login",
        "/register",
        "/verify-email",
        "/forgot-password",
        "/reset-password",
        "/donations",
        "/dashboard/donor",
        "/dashboard/ngo",
        "/dashboard/volunteer",
        "/dashboard/admin",
        "/api/docs",
    ):
        r = c.get(route)
        assert r.status_code == 200
        assert r.headers.get("X-Content-Type-Options") == "nosniff"
        assert "frame-ancestors 'none'" in r.headers.get("Content-Security-Policy", "")

    spec = c.get("/api/openapi.json")
    assert spec.status_code == 200
    assert "/api/v1/donations" in spec.get_json()["paths"]

    h = c.get("/api/v1/health")
    assert h.status_code == 200
    assert h.get_json()["ok"] is True


def test_email_verification_password_policy_lockout_and_refresh_rotation(client):
    c, app = client
    assert c.post("/api/v1/auth/register", json={"full_name": "W", "email": "alice@test.local", "password": "short1", "role": "donor"}).status_code == 400
    assert c.post("/api/v1/auth/register", json={"full_name": "W", "email": "alice@test.local", "password": "AlicePassword123", "role": "donor"}).status_code == 400

    reg = c.post("/api/v1/auth/register", json={"full_name": "Alice", "email": "alice@test.local", "password": "StrongPass123", "role": "donor"})
    assert reg.status_code == 201
    assert c.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "StrongPass123"}).status_code == 403

    vtok = _extract_last_token(app, "alice@test.local")
    assert c.post("/api/v1/auth/verify-email", json={"token": vtok}).status_code == 200
    login = c.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "StrongPass123"})
    assert login.status_code == 200
    csrf_cookie = c.get_cookie("fb_csrf", domain="localhost")
    assert csrf_cookie is not None

    assert c.post("/api/v1/auth/refresh").status_code == 403
    assert c.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf_cookie.value}).status_code == 200

    assert c.post("/api/v1/auth/forgot-password", json={"email": "nonexistent@test.local"}).status_code == 200
    assert c.post("/api/v1/auth/forgot-password", json={"email": "alice@test.local"}).status_code == 200
    rtok = _extract_last_token(app, "alice@test.local")
    assert c.post("/api/v1/auth/reset-password", json={"token": rtok, "new_password": "ResetPass1234"}).status_code == 200

    new_csrf = c.get_cookie("fb_csrf", domain="localhost").value
    assert c.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf}).status_code == 401

    for _ in range(5):
        c.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "WrongPass1234"})
    assert c.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "ResetPass1234"}).status_code == 423


def test_login_distinguishes_invalid_credentials_from_unverified_email(client):
    c, app = client
    unknown = c.post("/api/v1/auth/login", json={"email": "nobody@test.local", "password": "Whatever123"})
    assert unknown.status_code == 401
    assert unknown.get_json()["error"]["code"] == "INVALID_CREDENTIALS"

    reg = c.post(
        "/api/v1/auth/register",
        json={"full_name": "Alice", "email": "alice@test.local", "password": "StrongPass123", "role": "donor"},
    )
    assert reg.status_code == 201

    wrong = c.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "WrongPass123"})
    assert wrong.status_code == 401
    assert wrong.get_json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert "Invalid email or password" in wrong.get_json()["error"]["message"]

    unverified = c.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "StrongPass123"})
    assert unverified.status_code == 403
    assert unverified.get_json()["error"]["code"] == "EMAIL_UNVERIFIED"

    token = _extract_last_token(app, "alice@test.local")
    assert c.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    ok_login = c.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "StrongPass123"})
    assert ok_login.status_code == 200
    assert ok_login.get_json()["ok"] is True
    assert ok_login.get_json()["data"]["token"]


def test_seed_demo_accounts_can_login_even_if_previously_unverified(client):
    c, app = client
    with app.app_context():
        leftover = User(full_name="Old Donor", email="donor@foodbridge.demo", role="donor", email_verified=False)
        leftover.set_password("DonorPass123")
        db.session.add(leftover)
        db.session.commit()
        seed_demo_data()
        refreshed = User.query.filter_by(email="donor@foodbridge.demo").first()
        assert refreshed.email_verified is True

    demo_accounts = [
        ("donor@foodbridge.demo", "DonorPass123", "donor"),
        ("ngo@foodbridge.demo", "NgoPass1234", "ngo"),
        ("volunteer@foodbridge.demo", "VolPass1234", "volunteer"),
        ("admin@foodbridge.demo", "AdminPass123", "admin"),
    ]
    for email, password, role in demo_accounts:
        login = c.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.get_json()
        assert login.get_json()["data"]["user"]["role"] == role


def test_donor_ngo_verification_geo_pagination_reports_and_privacy(client):
    c, app = client
    donor_tok = _register_and_verify(c, app, "donor@test.local", "donor", "Cafe Green", 21.1425, 79.0607)
    ngo1_tok = _register_and_verify(c, app, "ngo1@test.local", "ngo", "Asha NGO", 21.1458, 79.0882)
    ngo2_tok = _register_and_verify(c, app, "ngo2@test.local", "ngo", "Seva NGO", 21.1539, 79.0715)
    vol_tok = _register_and_verify(c, app, "vol@test.local", "volunteer", "Rohan Volunteer")
    admin_tok = _make_admin(c, app)

    assert c.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"title": "Fresh Veg Biryani", "quantity": 40, "address": "14 Dharampeth, Nagpur"},
    ).status_code == 403
    pending_donors = c.get("/api/v1/admin/summary").get_json()["data"]["pending_donors"]
    assert pending_donors == 1
    admin_users = c.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).get_json()["data"]
    donor_user = next(user for user in admin_users if user["role"] == "donor")
    assert donor_user["donor_profile"]["verification_status"] == "pending"

    with app.app_context():
        from app.models import DonorProfile
        dp_id = DonorProfile.query.first().id
    approval = c.patch(
        f"/api/v1/admin/donors/{dp_id}/verify",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"verification_status": "verified", "note": "FSSAI checked"},
    )
    assert approval.status_code == 200
    assert approval.get_json()["data"]["verification_status"] == "verified"
    assert c.get("/api/v1/admin/summary").get_json()["data"]["pending_donors"] == 0

    for org in c.get("/api/v1/ngos").get_json()["data"]:
        assert c.patch(
            f"/api/v1/admin/ngos/{org['id']}/verify",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"verification_status": "verified", "note": "Docs verified"},
        ).status_code == 200

    buf = io.BytesIO()
    Image.new("RGB", (20, 20), color="green").save(buf, format="PNG")
    buf.seek(0)
    good_up = c.post(
        "/api/v1/donations/uploads/image",
        headers={"Authorization": f"Bearer {donor_tok}"},
        data={"image": (buf, "meal.png")},
        content_type="multipart/form-data",
    )
    assert good_up.status_code == 201
    img_url = good_up.get_json()["data"]["image_url"]

    don = c.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "title": "Fresh Veg Biryani",
            "category": "Cooked Meals",
            "quantity": 40,
            "servings": 40,
            "expiry_hours": 3,
            "address": "14 Dharampeth Main Rd, Nagpur",
            "city": "Nagpur",
            "latitude": 21.1425,
            "longitude": 79.0607,
            "image_url": img_url,
        },
    )
    assert don.status_code == 201
    did = don.get_json()["data"]["id"]

    # Geo bounding box + Haversine sort + pagination meta
    geo_res = c.get("/api/v1/donations?lat=21.1458&lng=79.0882&radius_km=10&sort=distance&page=1&per_page=5")
    assert geo_res.status_code == 200
    assert geo_res.get_json()["meta"]["total"] == 1
    assert geo_res.get_json()["data"][0]["distance_km"] is not None

    # Matching score endpoint
    m_res = c.get(f"/api/v1/donations/{did}/matches")
    assert m_res.status_code == 200
    assert len(m_res.get_json()["data"]["matches"]) == 2

    # Privacy before acceptance
    pub = c.get(f"/api/v1/donations/{did}", headers={"Authorization": f"Bearer {ngo1_tok}"}).get_json()["data"]
    assert pub["address"] == "Nagpur"
    assert pub["donor_phone"] == ""
    assert pub["latitude"] == 21.14

    r1 = c.post(f"/api/v1/donations/{did}/requests", headers={"Authorization": f"Bearer {ngo1_tok}"}, json={"requested_quantity": 40})
    r2 = c.post(f"/api/v1/donations/{did}/requests", headers={"Authorization": f"Bearer {ngo2_tok}"}, json={"requested_quantity": 30})
    req1_id, req2_id = r1.get_json()["data"]["id"], r2.get_json()["data"]["id"]

    assert c.patch(f"/api/v1/requests/{req1_id}", headers={"Authorization": f"Bearer {donor_tok}"}, json={"action": "accept"}).status_code == 200
    assert c.patch(f"/api/v1/requests/{req2_id}", headers={"Authorization": f"Bearer {donor_tok}"}, json={"action": "accept"}).status_code == 400

    accepted_view = c.get(f"/api/v1/donations/{did}", headers={"Authorization": f"Bearer {ngo1_tok}"}).get_json()["data"]
    assert accepted_view["address"] == "14 Dharampeth Main Rd, Nagpur"
    assert accepted_view["donor_phone"] == "+91-9800000010"

    code = c.get("/api/v1/pickups", headers={"Authorization": f"Bearer {vol_tok}"}).get_json()["data"][0]["pickup_code"]
    assert c.patch(f"/api/v1/donations/{did}/status", headers={"Authorization": f"Bearer {vol_tok}"}, json={"status": "Collected", "pickup_code": code}).status_code == 200
    assert c.patch(f"/api/v1/donations/{did}/status", headers={"Authorization": f"Bearer {vol_tok}"}, json={"status": "Completed", "beneficiaries_served": 40}).status_code == 200

    # CSV & PDF reports
    assert "text/csv" in c.get("/api/v1/reports/donor-monthly?format=csv", headers={"Authorization": f"Bearer {donor_tok}"}).content_type
    assert "application/pdf" in c.get("/api/v1/reports/ngo-distribution?format=pdf", headers={"Authorization": f"Bearer {ngo1_tok}"}).content_type


def test_rag_openclaw_mcp_and_hmac_n8n(client):
    c, app = client
    donor_tok = _register_and_verify(c, app, "d2@test.local", "donor")
    admin_tok = _make_admin(c, app)

    assert c.post("/api/v1/ai/suggest-category", json={"title": "Hot Dal Rice Packets"}).get_json()["data"]["suggested_category"] == "Cooked Meals"
    assert len(c.post("/api/v1/ai/rag-query", json={"question": "How long can cooked meals be stored?"}).get_json()["data"]["sources"]) > 0

    oc_donor = c.post("/api/v1/ai/openclaw", headers={"Authorization": f"Bearer {donor_tok}"}, json={"question": "Show admin summary stats"})
    assert "not authorized" in oc_donor.get_json()["data"]["answer"].lower()
    oc_admin = c.post("/api/v1/ai/openclaw", headers={"Authorization": f"Bearer {admin_tok}"}, json={"question": "Show admin summary stats"})
    assert "admin_platform_summary" in oc_admin.get_json()["data"]["executed_tools"]

    # HMAC-signed n8n webhook verification
    raw_payload = json.dumps({"action": "expire_overdue_donations", "data": {"source": "n8n"}}).encode("utf-8")
    sig = hmac.new(b"pytest-n8n-secret-16", raw_payload, hashlib.sha256).hexdigest()
    assert c.post("/api/v1/webhooks/n8n", data=raw_payload, content_type="application/json", headers={"X-FoodBridge-Signature": "invalid"}).status_code == 403
    assert c.post("/api/v1/webhooks/n8n", data=raw_payload, content_type="application/json", headers={"X-FoodBridge-Signature": sig}).status_code == 200

    tools = mcp_handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, app_override=app)
    assert len(tools["result"]["tools"]) == 6
