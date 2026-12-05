# FoodBridge REST API v1 Documentation

Base URL: `/api/v1`  
Response format: `{"success": bool, "message": str, "data": any}`  
Authentication: `HttpOnly` Flask session cookie or `Authorization: Bearer <token>`.

## Endpoints
- `GET /api/v1/health` — Platform, DB dialect, AI modules, and record counts
- `POST /api/v1/auth/register` — Register `donor`, `ngo`, or `volunteer` (enforces 8+ char alphanumeric password)
- `POST /api/v1/auth/login` — Rate-limited login returning session + Bearer token
- `POST /api/v1/auth/logout` — Clear session
- `GET /api/v1/auth/me` — Current authenticated user profile
- `PATCH /api/v1/auth/password` — Secure password rotation
- `PATCH /api/v1/profile` — Update role-specific profile & coordinates
- `POST /api/v1/uploads/image` — Secure food image upload (`png`, `jpg`, `jpeg`, `webp`, max 5 MB)
- `GET /api/v1/donations` — Filter by `q`, `category`, `status`, `mine`, `lat`, `lng`, `max_km`
- `POST /api/v1/donations` — Publish donation (`donor`, `admin`)
- `GET /api/v1/donations/<id>` — Donation details (private address/phone masked)
- `PATCH /api/v1/donations/<id>` — Edit eligible donation (`donor`, `admin`)
- `DELETE /api/v1/donations/<id>` — Delete eligible donation (`donor`, `admin`)
- `PATCH /api/v1/donations/<id>/status` — Transition status (`Pickup Scheduled`, `Collected`, `Completed`, `Cancelled`)
- `POST /api/v1/donations/<id>/requests` — Submit NGO pickup request
- `GET /api/v1/requests/my` — List user's requests (reveals pickup code & address once Accepted)
- `PATCH /api/v1/requests/<id>` — `accept` (single-winner lock), `reject`, or `cancel`
- `GET /api/v1/pickups` — List pickup assignments
- `POST /api/v1/pickups/<id>/claim` — Volunteer claims unassigned pickup
- `GET /api/v1/distributions` — Completed distribution records
- `GET/POST /api/v1/beneficiaries` — NGO beneficiary group management
- `GET/POST /api/v1/reviews` — Post-handover ratings & comments
- `GET/POST /api/v1/complaints` — Submit/view safety complaints
- `PATCH /api/v1/admin/complaints/<id>` — Admin complaint resolution
- `GET /api/v1/matches/<donation_id>` — Controlled AI Matching Agent recommendations
- `POST /api/v1/ai/suggest-category` — LLM + Vector RAG food metadata suggestion
- `POST /api/v1/ai/rag-query` — Grounded RAG Q&A with chunk citations
- `POST /api/v1/ai/openclaw` — Role-scoped OpenClaw assistant
- `GET/POST /api/v1/ai/usage-logs` — Search/filter/CSV-export AI Usage Logs
- `GET /api/v1/ngos`, `PATCH /api/v1/admin/ngos/<id>/verify`, `GET /api/v1/admin/users`, `PATCH /api/v1/admin/users/<id>/suspend`, `GET /api/v1/admin/audit-logs`, `GET /api/v1/admin/summary`
- `GET /api/v1/automation/events`, `POST /api/v1/automation/run-expiry-check`, `POST /api/v1/webhooks/n8n`
