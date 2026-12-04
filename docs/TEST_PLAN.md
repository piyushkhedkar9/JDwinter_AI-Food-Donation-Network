# FoodBridge Test Plan & Automated Verification

Automated suite: `tests/test_app.py` (run with `python -m unittest discover -s tests -v` or `pytest -v`).

| Test ID | Scenario | Expected Result | Automated Coverage |
|---|---|---|---|
| TC-01 | Health endpoint & web routes (`/`, `/donations`, `/dashboard`) | HTTP 200 and valid JSON status | `test_health_and_web_pages` |
| TC-02 | Duplicate email registration & invalid login password | HTTP 409 on duplicate, HTTP 401 on wrong password | `test_duplicate_email_and_bad_login_rejected` |
| TC-03 | Invalid donation (`quantity <= 0`) | HTTP 400 validation error | `test_end_to_end_donation_request_single_winner_and_lifecycle` |
| TC-04 | Publish valid donation & run Smart NGO Matching | HTTP 201 + ranked NGOs with 0–100 breakdown | `test_end_to_end_donation_request_single_winner_and_lifecycle` |
| TC-05 | Competing NGO requests on same donation | Only one request accepted; other auto-rejected; second accept returns HTTP 400 | `test_end_to_end_donation_request_single_winner_and_lifecycle` |
| TC-06 | Lifecycle state transition guard & pickup code check | Jumping `Accepted -> Completed` returns HTTP 400; `Accepted -> Collected -> Completed` succeeds | `test_end_to_end_donation_request_single_winner_and_lifecycle` |
| TC-07 | RAG food categorization & Q&A retrieval | Returns suggested category, `requires_human_confirmation=True`, and cited source chunks | `test_rag_endpoints_and_n8n_webhook_security` |
| TC-08 | Inbound n8n webhook authentication | Wrong `X-FoodBridge-Secret` returns HTTP 403; valid secret returns HTTP 200 | `test_rag_endpoints_and_n8n_webhook_security` |
| TC-09 | MCP stdio JSON-RPC server (`initialize`, `tools/list`, `tools/call`) | Lists tools and executes `suggest_food_category` cleanly | `test_mcp_server_protocol` |
