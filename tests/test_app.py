import json
import os
import tempfile
import pytest

from app import create_app, db
from app.models import Organization, User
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
            "SECRET_KEY": "pytest-secret-key",
            "VECTOR_DB_PATH": vec_path,
            "N8N_WEBHOOK_URL": "",
            "N8N_WEBHOOK_SECRET": "pytest-n8n-secret",
        }
    )
    with app.test_client() as test_client:
        yield test_client, app

    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
    os.close(db_fd)
    for path in (db_path, vec_path):
        if os.path.exists(path):
            os.unlink(path)


def _register(client, email, role, name="Test User", lat=21.1425, lng=79.0607):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "Password123",
            "role": role,
            "phone": "+91-9800000010",
            "address": "Dharampeth, Nagpur",
            "city": "Nagpur",
            "latitude": lat,
            "longitude": lng,
            "organization_name": name,
            "food_needs": "Cooked Meals, Bakery",
            "capacity_servings": 80,
        },
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["data"]["token"]


def _make_admin(client, app):
    with app.app_context():
        admin = User(full_name="Admin", email="admin@test.local", role="admin")
        admin.set_password("Admin1234")
        db.session.add(admin)
        db.session.commit()
    r = client.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": "Admin1234"})
    assert r.status_code == 200
    return r.get_json()["data"]["token"]


def test_public_pages_and_health(client):
    c, _ = client
    for route in ("/", "/login", "/register", "/donations", "/dashboard/donor", "/dashboard/ngo", "/dashboard/volunteer", "/dashboard/admin"):
        assert c.get(route).status_code == 200
    h = c.get("/api/v1/health")
    assert h.status_code == 200
    assert h.get_json()["status"] == "Running Successfully"


def test_password_strength_duplicate_email_and_auth(client):
    c, _ = client
    weak = c.post(
        "/api/v1/auth/register",
        json={"full_name": "Weak", "email": "weak@test.local", "password": "short", "role": "donor"},
    )
    assert weak.status_code == 400

    tok = _register(c, "donor1@test.local", "donor")
    dup = c.post(
        "/api/v1/auth/register",
        json={"full_name": "Dup", "email": "donor1@test.local", "password": "Password123", "role": "donor"},
    )
    assert dup.status_code == 409

    bad = c.post("/api/v1/auth/login", json={"email": "donor1@test.local", "password": "WrongPassword1"})
    assert bad.status_code == 401

    chg = c.patch(
        "/api/v1/auth/password",
        headers={"Authorization": f"Bearer {tok}"},
        json={"current_password": "Password123", "new_password": "NewPassword123"},
    )
    assert chg.status_code == 200


def test_full_donation_workflow_geolocation_and_rbac(client):
    c, app = client
    donor_tok = _register(c, "donor@test.local", "donor", "Cafe Green", 21.1425, 79.0607)
    ngo1_tok = _register(c, "ngo1@test.local", "ngo", "Asha NGO", 21.1458, 79.0882)
    ngo2_tok = _register(c, "ngo2@test.local", "ngo", "Seva NGO", 21.1539, 79.0715)
    vol_tok = _register(c, "vol@test.local", "volunteer", "Rohan Volunteer")
    admin_tok = _make_admin(c, app)

    # Verify both NGOs as admin (non-admin rejected)
    orgs = c.get("/api/v1/ngos").get_json()["data"]
    for org in orgs:
        forbid = c.patch(
            f"/api/v1/admin/ngos/{org['id']}/verify",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={"verification_status": "verified"},
        )
        assert forbid.status_code == 403
        ok = c.patch(
            f"/api/v1/admin/ngos/{org['id']}/verify",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"verification_status": "verified"},
        )
        assert ok.status_code == 200

    # Invalid donation rejected
    bad_don = c.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"title": "Biryani", "quantity": 0, "address": "Nagpur"},
    )
    assert bad_don.status_code == 400

    # Valid donation created
    don = c.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "title": "Fresh Veg Biryani",
            "category": "Cooked Meals",
            "quantity": 40,
            "servings": 40,
            "expiry_hours": 3,
            "address": "Dharampeth, Nagpur",
            "city": "Nagpur",
            "latitude": 21.1425,
            "longitude": 79.0607,
        },
    )
    assert don.status_code == 201
    did = don.get_json()["data"]["id"]

    # Geolocation & AI Matching Agent
    near = c.get("/api/v1/donations?lat=21.1458&lng=79.0882&max_km=10").get_json()["data"]
    assert len(near) == 1
    assert near[0]["distance_km"] is not None

    matches = c.get(f"/api/v1/matches/{did}").get_json()["data"]["matches"]
    assert len(matches) == 2
    assert matches[0]["score"] > 0

    # Competing NGO requests -> single-winner transaction lock
    r1 = c.post(f"/api/v1/donations/{did}/requests", headers={"Authorization": f"Bearer {ngo1_tok}"}, json={"requested_quantity": 40})
    r2 = c.post(f"/api/v1/donations/{did}/requests", headers={"Authorization": f"Bearer {ngo2_tok}"}, json={"requested_quantity": 30})
    assert r1.status_code == 201 and r2.status_code == 201
    req1_id = r1.get_json()["data"]["id"]
    req2_id = r2.get_json()["data"]["id"]

    acc = c.patch(f"/api/v1/requests/{req1_id}", headers={"Authorization": f"Bearer {donor_tok}"}, json={"action": "accept"})
    assert acc.status_code == 200
    assert c.patch(f"/api/v1/requests/{req2_id}", headers={"Authorization": f"Bearer {donor_tok}"}, json={"action": "accept"}).status_code == 400

    # Volunteer pickup & delivery -> creates DistributionRecord
    pickups = c.get("/api/v1/pickups", headers={"Authorization": f"Bearer {vol_tok}"}).get_json()["data"]
    assert len(pickups) == 1
    code = pickups[0]["pickup_code"]

    assert c.patch(f"/api/v1/donations/{did}/status", headers={"Authorization": f"Bearer {vol_tok}"}, json={"status": "Collected", "pickup_code": code}).status_code == 200
    assert c.patch(f"/api/v1/donations/{did}/status", headers={"Authorization": f"Bearer {vol_tok}"}, json={"status": "Completed", "beneficiaries_served": 40}).status_code == 200
    dists = c.get("/api/v1/distributions", headers={"Authorization": f"Bearer {ngo1_tok}"}).get_json()["data"]
    assert len(dists) == 1
    assert dists[0]["beneficiaries_served"] == 40


def test_rag_openclaw_mcp_n8n_and_ai_usage_logs(client):
    c, app = client
    donor_tok = _register(c, "d2@test.local", "donor")
    admin_tok = _make_admin(c, app)

    # AI Category suggestion + RAG query
    sug = c.post("/api/v1/ai/suggest-category", json={"title": "Hot Dal Rice Packets"})
    assert sug.status_code == 200
    assert sug.get_json()["data"]["suggested_category"] == "Cooked Meals"

    rag = c.post("/api/v1/ai/rag-query", json={"question": "How long can cooked meals be stored?"})
    assert rag.status_code == 200
    assert len(rag.get_json()["data"]["sources"]) > 0

    # OpenClaw RBAC check: donor cannot access admin summary, admin can
    oc_donor = c.post("/api/v1/ai/openclaw", headers={"Authorization": f"Bearer {donor_tok}"}, json={"question": "Show admin summary stats"})
    assert oc_donor.status_code == 200
    assert "not authorized" in oc_donor.get_json()["data"]["answer"].lower()

    oc_admin = c.post("/api/v1/ai/openclaw", headers={"Authorization": f"Bearer {admin_tok}"}, json={"question": "Show admin summary stats"})
    assert oc_admin.status_code == 200
    assert "admin_platform_summary" in oc_admin.get_json()["data"]["executed_tools"]

    # n8n webhook secret enforcement
    assert c.post("/api/v1/webhooks/n8n", headers={"X-FoodBridge-Secret": "bad"}, json={"action": "expire_overdue_donations"}).status_code == 403
    assert c.post("/api/v1/webhooks/n8n", headers={"X-FoodBridge-Secret": "pytest-n8n-secret"}, json={"action": "expire_overdue_donations"}).status_code == 200

    # MCP server tools & authorization
    tools = mcp_handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, app_override=app)
    assert len(tools["result"]["tools"]) == 6
    denied_stats = mcp_handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_platform_statistics", "arguments": {"role": "guest"}}}, app_override=app)
    assert "Authorization denied" in denied_stats["result"]["content"][0]["text"]
    rag_tool = mcp_handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_food_guidelines", "arguments": {"question": "cooked meals"}}}, app_override=app)
    assert "sources" in json.loads(rag_tool["result"]["content"][0]["text"])

    # AI Usage Log creation & CSV export
    log_resp = c.post(
        "/api/v1/ai/usage-logs",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"tool_name": "Pytest", "task_performed": "Automated verification", "prompt_used": "Run full suite", "ai_output": "All assertions passed"},
    )
    assert log_resp.status_code == 201
    csv_resp = c.get("/api/v1/ai/usage-logs?format=csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.content_type
