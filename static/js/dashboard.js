async function refreshDashboard() {
    await Promise.all([
        loadDashboardSummary(),
        loadDonationSelector(),
        loadMyRequests(),
        loadCollections(),
        loadN8nEvents(),
        loadNgosAdmin(),
    ]);
}

async function loadDashboardSummary() {
    const res = await apiFetch("/api/admin/summary");
    if (!res.ok || !res.body.success) return;
    const d = res.body.data;
    document.getElementById("dashActive").textContent = d.active_donations;
    document.getElementById("dashCompleted").textContent = d.completed_donations;
    document.getElementById("dashPendingReq").textContent = d.pending_requests;
    document.getElementById("dashWorkflowCount").textContent = d.workflow_events;
}

async function loadDonationSelector() {
    const select = document.getElementById("matchDonationSelect");
    if (!select) return;
    const res = await apiFetch("/api/donations");
    if (!res.ok || !res.body.success) return;
    const items = res.body.data || [];
    if (!items.length) {
        select.innerHTML = `<option value="">No donations available</option>`;
        return;
    }
    const urlParams = new URLSearchParams(window.location.search);
    const preferredId = urlParams.get("donation");
    select.innerHTML = items
        .map((d) => `<option value="${d.id}" ${String(d.id) === preferredId ? "selected" : ""}>#${d.id} - ${escapeHtml(d.title)} (${escapeHtml(d.status)})</option>`)
        .join("");
    await loadSmartMatches();
}

async function loadSmartMatches() {
    const select = document.getElementById("matchDonationSelect");
    const box = document.getElementById("matchResults");
    if (!select || !box || !select.value) return;

    const res = await apiFetch(`/api/matches/${select.value}`);
    if (!res.ok || !res.body.success) {
        box.innerHTML = `<p class="alert alert-error">Failed to compute matches.</p>`;
        return;
    }
    const matches = res.body.data.matches || [];
    if (!matches.length) {
        box.innerHTML = `<p style="color: var(--muted);">No verified NGOs found.</p>`;
        return;
    }
    box.innerHTML = matches
        .map(
            (m, idx) => `
        <div class="card" style="padding:14px;">
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <strong>#${idx + 1} ${escapeHtml(m.ngo)}</strong>
                <span class="badge badge-available">Score: ${m.score}/100</span>
            </div>
            <div style="font-size:12px; color:var(--muted); margin:6px 0;">
                Loc: ${m.breakdown.location}/30 | Urgency: ${m.breakdown.urgency}/25 | Cap: ${m.breakdown.capacity}/20 | Need: ${m.breakdown.category}/15 | Verified: ${m.breakdown.verification}/10
            </div>
            <div style="font-size:13px;">${m.reasons.map((r) => `• ${escapeHtml(r)}`).join("<br>")}</div>
        </div>`
        )
        .join("");
}

function askSampleRag(q) {
    document.getElementById("ragInput").value = q;
    runRagQuery(q);
}

async function submitRagQuery(event) {
    event.preventDefault();
    const q = document.getElementById("ragInput").value.trim();
    if (q) await runRagQuery(q);
}

async function runRagQuery(question) {
    const out = document.getElementById("ragOutput");
    out.innerHTML = `<p style="color:var(--muted);">Retrieving vector matches...</p>`;
    const res = await apiFetch("/api/ai/rag-query", {
        method: "POST",
        body: JSON.stringify({ question }),
    });
    if (!res.ok || !res.body.success) {
        out.innerHTML = `<div class="alert alert-error">${escapeHtml(res.body.message || "RAG query failed")}</div>`;
        return;
    }
    const d = res.body.data;
    const sources = (d.sources || [])
        .map(
            (s) =>
                `<div class="rag-chunk"><strong>[${escapeHtml(s.id)}] ${escapeHtml(s.title)}</strong> (cosine: ${s.score})<br>${escapeHtml(s.content)}</div>`
        )
        .join("");
    out.innerHTML = `
        <div class="ai-box" style="white-space:pre-line;">
            <strong>Mode:</strong> ${escapeHtml(d.mode)}<br>${escapeHtml(d.answer)}
        </div>
        <div class="rag-sources">${sources}</div>
    `;
}

async function loadMyRequests() {
    const box = document.getElementById("myRequestsList");
    if (!box) return;
    if (!currentUser) {
        box.innerHTML = `<p style="color:var(--muted);">Sign in (e.g. Demo Donor or NGO) to view and manage requests.</p>`;
        return;
    }
    const res = await apiFetch("/api/requests/my");
    if (!res.ok || !res.body.success) {
        box.innerHTML = `<p style="color:var(--muted);">No request data available for this role.</p>`;
        return;
    }
    const reqs = res.body.data || [];
    if (!reqs.length) {
        box.innerHTML = `<p style="color:var(--muted);">No requests yet. Request a donation on the Donations page.</p>`;
        return;
    }
    box.innerHTML = reqs
        .map((r) => {
            const canDecide =
                r.status === "Pending" && (currentUser.role === "donor" || currentUser.role === "admin");
            const canCancel =
                r.status === "Pending" && currentUser.role === "ngo";
            return `
            <div class="card" style="padding:12px;">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <strong>${escapeHtml(r.donation_title)}</strong>
                    ${statusBadge(r.status)}
                </div>
                <div style="font-size:13px; color:var(--muted); margin:6px 0;">
                    Receiver: ${escapeHtml(r.receiver_name)} | Qty: ${r.requested_quantity} | ETA: ${r.estimated_pickup_minutes}m
                </div>
                <div style="display:flex; gap:8px; flex-wrap:wrap;">
                    ${canDecide ? `<button class="btn-sm" onclick="handleRequestDecision(${r.id}, 'accept')">Accept Request</button>
                    <button class="btn-danger btn-sm" onclick="handleRequestDecision(${r.id}, 'reject')">Reject</button>` : ""}
                    ${canCancel ? `<button class="btn-secondary btn-sm" onclick="handleRequestDecision(${r.id}, 'cancel')">Cancel</button>` : ""}
                </div>
            </div>`;
        })
        .join("");
}

async function handleRequestDecision(reqId, action) {
    const res = await apiFetch(`/api/requests/${reqId}`, {
        method: "PATCH",
        body: JSON.stringify({ action }),
    });
    if (res.ok && res.body.success) {
        showAlert("dashRequestAlert", res.body.message, true);
        refreshDashboard();
    } else {
        showAlert("dashRequestAlert", res.body.message || "Action failed", false);
    }
}

async function loadCollections() {
    const box = document.getElementById("collectionsList");
    if (!box) return;
    if (!currentUser) {
        box.innerHTML = `<p style="color:var(--muted);">Sign in to manage active pickups.</p>`;
        return;
    }
    const res = await apiFetch("/api/collections");
    if (!res.ok || !res.body.success) return;
    const cols = res.body.data || [];
    if (!cols.length) {
        box.innerHTML = `<p style="color:var(--muted);">No accepted pickups scheduled yet.</p>`;
        return;
    }
    box.innerHTML = cols
        .map(
            (c) => `
        <div class="card" style="padding:12px;">
            <div style="display:flex; justify-content:space-between;">
                <strong>${escapeHtml(c.donation_title)}</strong>
                ${statusBadge(c.status)}
            </div>
            <div style="font-size:13px; color:var(--muted); margin:6px 0;">
                Pickup Code: <strong>${escapeHtml(c.pickup_code)}</strong> | Volunteer: ${escapeHtml(c.volunteer_name)}
            </div>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
                ${c.status === "Assigned" ? `<button class="btn-secondary btn-sm" onclick="advanceDonationStatus(${c.donation_id}, 'Pickup Scheduled')">Schedule Pickup</button>` : ""}
                ${c.status === "Assigned" || c.status === "On the Way" ? `<button class="btn-sm" onclick="advanceDonationStatus(${c.donation_id}, 'Collected', '${escapeHtml(c.pickup_code)}')">Mark Collected</button>` : ""}
                ${c.status === "Collected" ? `<button class="btn-sm" onclick="advanceDonationStatus(${c.donation_id}, 'Completed')">Mark Completed</button>` : ""}
            </div>
        </div>`
        )
        .join("");
}

async function advanceDonationStatus(donationId, status, pickupCode = "") {
    const res = await apiFetch(`/api/donations/${donationId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status, pickup_code: pickupCode }),
    });
    if (res.ok && res.body.success) {
        showAlert("dashRequestAlert", res.body.message, true);
        refreshDashboard();
    } else {
        showAlert("dashRequestAlert", res.body.message || "Update failed", false);
    }
}

async function loadN8nEvents() {
    const box = document.getElementById("n8nEventsList");
    if (!box) return;
    const res = await apiFetch("/api/automation/events");
    if (!res.ok || !res.body.success) return;
    const events = res.body.data || [];
    if (!events.length) {
        box.innerHTML = `<p style="color:var(--muted);">No automation events recorded yet. Publish or accept a donation to emit n8n webhooks.</p>`;
        return;
    }
    box.innerHTML = events
        .slice(0, 6)
        .map(
            (e) => `
        <div class="rag-chunk">
            <strong>${escapeHtml(e.event_type)}</strong> — status: <em>${escapeHtml(e.delivery_status)}</em>
            <div style="font-size:12px; color:var(--muted);">${escapeHtml(e.target_url)} | ${escapeHtml(e.created_at)}</div>
        </div>`
        )
        .join("");
}

async function triggerExpiryAutomation() {
    const res = await apiFetch("/api/automation/run-expiry-check", { method: "POST" });
    if (res.ok && res.body.success) {
        refreshDashboard();
    }
}

async function loadNgosAdmin() {
    const box = document.getElementById("ngosAdminList");
    if (!box) return;
    const res = await apiFetch("/api/ngos");
    if (!res.ok || !res.body.success) return;
    const ngos = res.body.data || [];
    const isAdmin = currentUser && currentUser.role === "admin";
    box.innerHTML = ngos
        .map(
            (n) => `
        <div class="card" style="padding:12px;">
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <strong>${escapeHtml(n.organization_name)}</strong>
                ${statusBadge(n.verification_status)}
            </div>
            <div style="font-size:13px; color:var(--muted); margin:4px 0;">
                Needs: ${escapeHtml(n.food_needs)} | Capacity: ${n.capacity_servings} servings
            </div>
            ${
                isAdmin && n.verification_status !== "verified"
                    ? `<button class="btn-sm" onclick="verifyNgo(${n.id}, 'verified')">Approve NGO</button>`
                    : ""
            }
        </div>`
        )
        .join("");
}

async function verifyNgo(orgId, status) {
    const res = await apiFetch(`/api/admin/ngos/${orgId}/verify`, {
        method: "PATCH",
        body: JSON.stringify({ verification_status: status }),
    });
    if (res.ok && res.body.success) {
        refreshDashboard();
    }
}

document.addEventListener("DOMContentLoaded", async () => {
    await loadCurrentUser();
    await refreshDashboard();
});
