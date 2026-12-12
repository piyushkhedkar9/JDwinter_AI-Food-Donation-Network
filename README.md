# FoodBridge — AI-Based Smart Food Donation & Distribution Network

Enterprise full-stack surplus food rescue platform built for **JD Winter School Activity 1**.

## Architecture Overview
- **Frontend:** HTML5, CSS3, Bootstrap 5, Chart.js, Leaflet + OpenStreetMap, Lucide Icons, modular Vanilla JavaScript (`core.js`, `donor.js`, `ngo.js`, `volunteer.js`, `admin.js`).
- **Four Dedicated Portals:**
  - `/dashboard/donor` — Restaurants, Hotels, Caterers, Event Organizers & Individual Donors
  - `/dashboard/ngo` — Verified NGOs, Interactive Map, AI Recommendations, Beneficiaries & Distributions
  - `/dashboard/volunteer` — Pickup Assignments, Route Map, Pickup Code Verification & Delivery Confirmation
  - `/dashboard/admin` — User & Organization Verification, Complaints, Audit Logs, OpenClaw, n8n Monitor & AI Usage Log
- **Backend & Database:** Python Flask REST API (`/api/v1/`), SQLAlchemy ORM, Flask-Migrate, PostgreSQL (primary via `DATABASE_URL` / Docker Compose) & SQLite (local dev/testing).
- **Mandatory AI & Automation Stack:**
  - **RAG + Vector DB (`vector_db_service.py`, `rag_service.py`):** Document chunking, TF-IDF vector indexing, similarity search with metadata filters, grounded LLM/synthesizer answers with citations.
  - **LLM Service (`llm_service.py`):** Configurable LLM API integration for food classification, descriptions, and RAG Q&A with business-rule validation.
  - **Controlled AI Matching Agent (`matching_agent.py`):** Haversine geolocation distance, urgency, capacity, food needs, and verification scoring.
  - **OpenClaw (`openclaw_service.py`):** Role-scoped tool orchestration with strict allowlists.
  - **MCP Server (`mcp_server.py`):** Stdio JSON-RPC 2.0 server exposing 6 read-only/role-checked FoodBridge tools.
  - **n8n Automation (`automation_service.py`, `n8n/foodbridge_donation_workflow.json`):** 7 automated event workflows + secret-authenticated inbound webhook.

## Installation & Execution (Windows / VS Code)
```bat
cd /d d:\JDwinterschoolprj
pip install -r requirements.txt
python run.py
```
Open `http://127.0.0.1:5000` in your browser.

### Local Development Seeding & Admin Setup
```bat
flask --app run db upgrade
flask --app run seed-demo
flask --app run create-admin
```
*(Demo seeding refuses to run when `ENV=production`.)*

Seeded demo accounts are already verified for local role testing:
- Donor: `donor@foodbridge.demo` / `DonorPass123`
- NGO: `ngo@foodbridge.demo` / `NgoPass1234`
- Volunteer: `volunteer@foodbridge.demo` / `VolPass1234`
- Admin: `admin@foodbridge.demo` / `AdminPass123`

Newly registered accounts still require email verification.

## Running Automated Tests (Pytest)
```bat
python -m pytest -v
```

## Docker Deployment (PostgreSQL + Flask + n8n)
```bat
docker compose up --build
```
- Web App: `http://localhost:5000`
- n8n Editor: `http://localhost:5678`
- PostgreSQL: `localhost:5432`
