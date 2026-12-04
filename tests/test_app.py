import json
import os
import tempfile
import unittest

from app import create_app, db
from app.models import Organization, User
from mcp_server import handle_request as mcp_handle_request


class FoodBridgeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path}",
                "SECRET_KEY": "test-secret",
                "N8N_WEBHOOK_URL": "",
                "N8N_WEBHOOK_SECRET": "test-n8n-secret",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def _register_and_token(self, email: str, role: str, name: str = "Test User") -> str:
        resp = self.client.post(
            "/api/auth/register",
            json={
                "full_name": name,
                "email": email,
                "password": "password123",
                "role": role,
                "address": "Dharampeth, Nagpur",
                "city": "Nagpur",
                "organization_name": name,
                "food_needs": "Cooked Meals, Bakery",
                "capacity_servings": 60,
            },
        )
        self.assertEqual(resp.status_code, 201, resp.get_json())
        return resp.get_json()["data"]["token"]

    def _create_admin_token(self) -> str:
        with self.app.app_context():
            admin = User(
                full_name="Admin User",
                email="admin@test.local",
                role="admin",
                city="Nagpur",
            )
            admin.set_password("admin123")
            db.session.add(admin)
            db.session.commit()
        resp = self.client.post(
            "/api/auth/login",
            json={"email": "admin@test.local", "password": "admin123"},
        )
        self.assertEqual(resp.status_code, 200)
        return resp.get_json()["data"]["token"]

    def test_health_and_web_pages(self) -> None:
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/donations").status_code, 200)
        self.assertEqual(self.client.get("/dashboard").status_code, 200)

        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["status"], "Running Successfully")

    def test_duplicate_email_and_bad_login_rejected(self) -> None:
        self._register_and_token("dup@test.local", "donor")
        dup = self.client.post(
            "/api/auth/register",
            json={"full_name": "X", "email": "dup@test.local", "password": "password123", "role": "donor"},
        )
        self.assertEqual(dup.status_code, 409)

        bad_login = self.client.post(
            "/api/auth/login",
            json={"email": "dup@test.local", "password": "wrongpassword"},
        )
        self.assertEqual(bad_login.status_code, 401)

    def test_end_to_end_donation_request_single_winner_and_lifecycle(self) -> None:
        donor_tok = self._register_and_token("donor1@test.local", "donor", "Cafe Donor")
        ngo1_tok = self._register_and_token("ngo1@test.local", "ngo", "Asha NGO")
        ngo2_tok = self._register_and_token("ngo2@test.local", "ngo", "Seva NGO")
        admin_tok = self._create_admin_token()

        # Unverified NGO cannot request
        orgs = self.client.get("/api/ngos").get_json()["data"]
        for org in orgs:
            v = self.client.patch(
                f"/api/admin/ngos/{org['id']}/verify",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"verification_status": "verified"},
            )
            self.assertEqual(v.status_code, 200)

        # Invalid donation (zero quantity) rejected
        bad_don = self.client.post(
            "/api/donations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={"title": "Biryani", "quantity": 0, "expiry_hours": 3, "address": "Dharampeth"},
        )
        self.assertEqual(bad_don.status_code, 400)

        # Donor publishes valid donation
        don_resp = self.client.post(
            "/api/donations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={
                "title": "Veg Biryani Packets",
                "description": "Event surplus meals",
                "category": "Cooked Meals",
                "quantity": 40,
                "unit": "packets",
                "expiry_hours": 3,
                "address": "Dharampeth, Nagpur",
                "city": "Nagpur",
            },
        )
        self.assertEqual(don_resp.status_code, 201)
        donation_id = don_resp.get_json()["data"]["id"]

        # Smart matching ranks verified NGOs
        matches_resp = self.client.get(f"/api/matches/{donation_id}")
        self.assertEqual(matches_resp.status_code, 200)
        matches = matches_resp.get_json()["data"]["matches"]
        self.assertEqual(len(matches), 2)
        self.assertGreater(matches[0]["score"], 0)

        # Two NGOs request the same donation
        r1 = self.client.post(
            f"/api/donations/{donation_id}/requests",
            headers={"Authorization": f"Bearer {ngo1_tok}"},
            json={"requested_quantity": 40},
        )
        r2 = self.client.post(
            f"/api/donations/{donation_id}/requests",
            headers={"Authorization": f"Bearer {ngo2_tok}"},
            json={"requested_quantity": 30},
        )
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        req1_id = r1.get_json()["data"]["id"]
        req2_id = r2.get_json()["data"]["id"]

        # Donor accepts first request -> second request auto-rejected (no double acceptance)
        acc = self.client.patch(
            f"/api/requests/{req1_id}",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={"action": "accept"},
        )
        self.assertEqual(acc.status_code, 200)
        self.assertEqual(acc.get_json()["data"]["status"], "Accepted")

        second_acc = self.client.patch(
            f"/api/requests/{req2_id}",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={"action": "accept"},
        )
        self.assertEqual(second_acc.status_code, 400)

        # Invalid jump directly to Completed fails
        bad_jump = self.client.patch(
            f"/api/donations/{donation_id}/status",
            headers={"Authorization": f"Bearer {ngo1_tok}"},
            json={"status": "Completed"},
        )
        self.assertEqual(bad_jump.status_code, 400)

        # Valid lifecycle progression
        pickup_code = self.client.get(
            f"/api/donations/{donation_id}",
            headers={"Authorization": f"Bearer {donor_tok}"},
        ).get_json()["data"]["pickup_code"]

        s1 = self.client.patch(
            f"/api/donations/{donation_id}/status",
            headers={"Authorization": f"Bearer {ngo1_tok}"},
            json={"status": "Collected", "pickup_code": pickup_code},
        )
        self.assertEqual(s1.status_code, 200)
        s2 = self.client.patch(
            f"/api/donations/{donation_id}/status",
            headers={"Authorization": f"Bearer {ngo1_tok}"},
            json={"status": "Completed"},
        )
        self.assertEqual(s2.status_code, 200)

    def test_rag_endpoints_and_n8n_webhook_security(self) -> None:
        # AI RAG category suggestion
        sug = self.client.post(
            "/api/ai/suggest-category",
            json={"title": "Hot Veg Biryani and Dal", "description": "Fresh lunch packets"},
        )
        self.assertEqual(sug.status_code, 200)
        data = sug.get_json()["data"]
        self.assertEqual(data["suggested_category"], "Cooked Meals")
        self.assertTrue(data["requires_human_confirmation"])
        self.assertGreater(len(data["rag_sources"]), 0)

        # RAG Q&A assistant
        rag = self.client.post(
            "/api/ai/rag-query",
            json={"question": "How long can cooked meals be stored safely?"},
        )
        self.assertEqual(rag.status_code, 200)
        self.assertGreater(len(rag.get_json()["data"]["sources"]), 0)

        # n8n webhook rejects wrong secret, accepts valid secret
        unauth_wh = self.client.post(
            "/api/webhooks/n8n",
            headers={"X-FoodBridge-Secret": "wrong"},
            json={"action": "expire_overdue_donations"},
        )
        self.assertEqual(unauth_wh.status_code, 403)

        auth_wh = self.client.post(
            "/api/webhooks/n8n",
            headers={"X-FoodBridge-Secret": "test-n8n-secret"},
            json={"action": "expire_overdue_donations", "data": {"source": "pytest"}},
        )
        self.assertEqual(auth_wh.status_code, 200)

    def test_mcp_server_protocol(self) -> None:
        init_res = mcp_handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init_res["result"]["serverInfo"]["name"], "foodbridge-mcp")

        tools_res = mcp_handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = [t["name"] for t in tools_res["result"]["tools"]]
        self.assertIn("rag_food_safety_query", tool_names)

        call_res = mcp_handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "suggest_food_category",
                    "arguments": {"title": "Fresh Bakery Bread"},
                },
            }
        )
        parsed = json.loads(call_res["result"]["content"][0]["text"])
        self.assertEqual(parsed["suggested_category"], "Bakery")


if __name__ == "__main__":
    unittest.main()
