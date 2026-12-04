# FoodBridge REST API Documentation

Base URL: `http://127.0.0.1:5000/api`  
Standard response envelope:
```json
{
  "success": true,
  "message": "Human-readable status message",
  "data": {}
}
```
Protected endpoints accept either a browser session cookie or `Authorization: Bearer <token>`.

## Endpoints

| Method & Path | Purpose | Auth / Role |
|---|---|---|
| `GET /api/health` | Service, RAG, n8n, and DB health check | Public |
| `POST /api/auth/register` | Register `donor`, `ngo`, or `volunteer` account | Public |
| `POST /api/auth/login` | Authenticate and return Bearer token + session | Public |
| `POST /api/auth/logout` | Clear active session | Public |
| `GET /api/auth/me` | Fetch current signed-in user | Authenticated |
| `GET /api/donations` | List/filter donations (`q`, `category`, `status`) | Public (private fields masked) |
| `POST /api/donations` | Publish a new food donation | `donor`, `admin` |
| `GET /api/donations/<id>` | Get donation details (+ requests for owner/admin) | Public / Owner |
| `POST /api/donations/<id>/requests` | Submit an NGO pickup request | Verified `ngo`, `admin` |
| `GET /api/requests/my` | List requests relevant to current user | Authenticated |
| `PATCH /api/requests/<id>` | `accept`, `reject`, or `cancel` a request | Owner / Receiver / Admin |
| `PATCH /api/donations/<id>/status` | Update status (`Pickup Scheduled`, `Collected`, `Completed`, `Cancelled`) | Authorized role |
| `GET /api/matches/<donation_id>` | Rank verified NGOs with score breakdown | Public |
| `POST /api/ai/suggest-category` | RAG-assisted category, expiry & storage suggestion | Public |
| `POST /api/ai/rag-query` | Query FoodBridge RAG safety & live DB assistant | Public |
| `GET /api/ngos` | List NGO profiles | Public / Admin |
| `PATCH /api/admin/ngos/<id>/verify` | Approve/reject NGO verification | `admin` |
| `GET /api/admin/summary` | Platform KPI summary counts | Public |
| `GET /api/collections` | List scheduled & completed pickups | Authenticated |
| `GET /api/automation/events` | View n8n webhook audit log | Public |
| `POST /api/automation/run-expiry-check` | Trigger overdue donation expiry check | Public / Dashboard |
| `POST /api/webhooks/n8n` | Inbound n8n automation webhook (`X-FoodBridge-Secret`) | Secret header |
