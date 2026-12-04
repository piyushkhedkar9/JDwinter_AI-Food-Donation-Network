# FoodBridge Project Modules

## Implemented Architecture (Option A: Full-Stack)
1. **Authentication & RBAC Module (`app/routes/api.py`, `app/models.py`)**
   - Password hashing via `werkzeug.security`, session cookies + Bearer tokens (`itsdangerous`), and role guards (`donor`, `ngo`, `volunteer`, `admin`).
2. **Database & Audit Layer (`app/models.py`)**
   - Relational SQLAlchemy models: `User`, `Organization`, `Donation`, `DonationRequest`, `Collection`, `Notification`, `StatusHistory`, and `WorkflowEvent`.
3. **Donation Lifecycle Service (`app/services/donation_service.py`)**
   - Field validation, strict state transitions, pickup code generation, and transactional single-winner request acceptance.
4. **RAG AI Service (`app/services/ai_service.py`)**
   - Pure-Python TF-IDF vector retriever indexing FoodBridge food-safety rules and live DB listings/NGOs, optional external LLM completion, and human-confirmed food metadata suggestion.
5. **Smart NGO Matching Service (`app/services/matching_service.py`)**
   - Weighted 0–100 multi-factor ranking engine with transparent score breakdown and match reasons.
6. **n8n Workflow Automation (`app/services/automation_service.py`, `n8n/foodbridge_donation_workflow.json`)**
   - Outbound event webhooks (`donation.created`, `donation.requested`, `request.accepted`, `donation.status_updated`) and secret-protected inbound `/api/webhooks/n8n` action endpoint.
7. **MCP Agent Server (`mcp_server.py`)**
   - Stdio JSON-RPC 2.0 server exposing FoodBridge tools to AI agents (e.g., OpenClaw).
8. **Responsive Web Frontend (`templates/`, `static/`)**
   - Landing page (`index.html`), Donation Marketplace & AI Suggest (`donations.html`), and AI/Automation/Lifecycle Dashboard (`dashboard.html`).
9. **Testing, Containers & CI/CD (`tests/`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`)**
   - End-to-end automated test suite, multi-container FoodBridge + n8n setup, and GitHub Actions CI.
