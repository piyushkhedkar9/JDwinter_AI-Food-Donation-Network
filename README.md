# FoodBridge — AI-Based Smart Food Donation & Distribution Network

Full-Stack Web/SaaS application built for **JD Winter School (Option A: Full-Stack)** combining surplus food rescue workflows with **RAG**, **n8n automation**, **MCP agent integration**, **SQLAlchemy**, **automated testing**, **Docker**, and **GitHub Actions CI/CD**.

## Key Features
- **Role-Based Auth (RBAC):** Donor, Verified NGO/Receiver, Volunteer, and Admin roles with password hashing (`werkzeug.security`) and session + Bearer token auth (`itsdangerous`).
- **Donation Lifecycle & Single-Winner Lock:** `Available -> Requested -> Accepted -> Pickup Scheduled -> Collected -> Completed` (plus `Cancelled` / `Expired`) with audit `StatusHistory` and pickup code verification.
- **RAG Food Safety & Copilot (`app/services/ai_service.py`):** TF-IDF vector retriever over food safety/shelf-life rules and live SQLite records, with optional LLM API enhancement (`LLM_API_KEY`) and deterministic grounded fallback.
- **Explainable Smart NGO Matching (`app/services/matching_service.py`):** 0–100 weighted scoring across distance (30%), urgency (25%), capacity (20%), food need alignment (15%), and verification (10%).
- **n8n Workflow Automation (`app/services/automation_service.py`, `n8n/foodbridge_donation_workflow.json`):** Outbound lifecycle webhook events logged in `WorkflowEvent`, plus inbound `/api/webhooks/n8n` endpoint for automated expiry sweeps.
- **MCP Server (`mcp_server.py`):** JSON-RPC 2.0 stdio MCP server exposing `list_available_donations`, `match_ngos_for_donation`, `rag_food_safety_query`, and `suggest_food_category`.

## Quick Start (Local)
```bat
cd /d d:\JDwinterschoolprj
pip install -r requirements.txt
python run.py
```
Open `http://127.0.0.1:5000`.

### Demo Accounts (Auto-seeded on first run)
- **Donor:** `donor@foodbridge.demo` / `demo1234`
- **Verified NGO:** `ngo@foodbridge.demo` / `demo1234`
- **Volunteer:** `volunteer@foodbridge.demo` / `demo1234`
- **Admin:** `admin@foodbridge.demo` / `admin1234`

## Running Tests
```bat
python -m unittest discover -s tests -v
```

## Running with Docker & n8n
```bat
docker compose up --build
```
- FoodBridge Web: `http://localhost:5000`
- n8n Workflow Editor: `http://localhost:5678` (import `n8n/foodbridge_donation_workflow.json`)
