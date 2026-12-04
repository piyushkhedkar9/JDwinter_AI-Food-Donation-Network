let currentUser = null;
let isRegisterMode = false;

async function apiFetch(url, options = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
    const token = localStorage.getItem("foodbridge_token");
    if (token) {
        headers["Authorization"] = `Bearer ${token}`;
    }
    const resp = await fetch(url, Object.assign({}, options, { headers, credentials: "same-origin" }));
    const data = await resp.json().catch(() => ({ success: false, message: "Invalid JSON response" }));
    return { ok: resp.ok, status: resp.status, body: data };
}

function showAlert(targetId, message, isSuccess = true) {
    const el = document.getElementById(targetId);
    if (!el) return;
    el.innerHTML = `<div class="alert ${isSuccess ? "alert-success" : "alert-error"}">${escapeHtml(message)}</div>`;
}

function escapeHtml(str) {
    return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function statusBadge(status) {
    const slug = String(status || "available").toLowerCase().replace(/\s+/g, "-");
    if (slug.includes("available")) return `<span class="badge badge-available">${escapeHtml(status)}</span>`;
    if (slug.includes("requested") || slug.includes("pending")) return `<span class="badge badge-requested">${escapeHtml(status)}</span>`;
    if (slug.includes("accepted") || slug.includes("completed") || slug.includes("verified") || slug.includes("collected") || slug.includes("scheduled")) {
        return `<span class="badge badge-accepted">${escapeHtml(status)}</span>`;
    }
    return `<span class="badge badge-expired">${escapeHtml(status)}</span>`;
}

async function loadCurrentUser() {
    const res = await apiFetch("/api/auth/me");
    const badge = document.getElementById("navUserBadge");
    const openBtn = document.getElementById("openAuthBtn");
    const logoutBtn = document.getElementById("logoutBtn");
    const roleHint = document.getElementById("roleHint");

    if (res.ok && res.body.success) {
        currentUser = res.body.data;
        if (badge) {
            badge.textContent = `${currentUser.full_name} (${currentUser.role.toUpperCase()})`;
            badge.classList.remove("hidden");
        }
        if (openBtn) openBtn.classList.add("hidden");
        if (logoutBtn) logoutBtn.classList.remove("hidden");
        if (roleHint) roleHint.textContent = `Signed in as ${currentUser.full_name} [${currentUser.role}]`;
    } else {
        currentUser = null;
        if (badge) badge.classList.add("hidden");
        if (openBtn) openBtn.classList.remove("hidden");
        if (logoutBtn) logoutBtn.classList.add("hidden");
        if (roleHint) roleHint.textContent = "Not signed in — pick a demo role or sign in.";
    }
    return currentUser;
}

function openAuthModal() {
    document.getElementById("authModal")?.classList.remove("hidden");
}

function closeAuthModal() {
    document.getElementById("authModal")?.classList.add("hidden");
}

function toggleAuthMode() {
    isRegisterMode = !isRegisterMode;
    document.getElementById("registerFields")?.classList.toggle("hidden", !isRegisterMode);
    document.getElementById("authModalTitle").textContent = isRegisterMode ? "Create FoodBridge Account" : "Sign In to FoodBridge";
    document.getElementById("authSubmitBtn").textContent = isRegisterMode ? "Register" : "Sign In";
    document.getElementById("toggleAuthBtn").textContent = isRegisterMode ? "Already registered? Sign In" : "Need an account? Register";
}

async function quickDemoLogin(email, password) {
    const res = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
    });
    if (res.ok && res.body.success) {
        localStorage.setItem("foodbridge_token", res.body.data.token);
        await loadCurrentUser();
        closeAuthModal();
        if (typeof loadDonations === "function") loadDonations();
        if (typeof refreshDashboard === "function") refreshDashboard();
    } else {
        showAlert("authAlert", res.body.message || "Demo login failed", false);
    }
}

async function submitAuthForm(event) {
    event.preventDefault();
    const email = document.getElementById("authEmail").value.trim();
    const password = document.getElementById("authPassword").value;

    const endpoint = isRegisterMode ? "/api/auth/register" : "/api/auth/login";
    const payload = isRegisterMode
        ? {
              full_name: document.getElementById("authName").value.trim(),
              role: document.getElementById("authRole").value,
              city: document.getElementById("authCity").value.trim(),
              address: document.getElementById("authAddress").value.trim(),
              email,
              password,
          }
        : { email, password };

    const res = await apiFetch(endpoint, { method: "POST", body: JSON.stringify(payload) });
    if (res.ok && res.body.success) {
        localStorage.setItem("foodbridge_token", res.body.data.token);
        await loadCurrentUser();
        closeAuthModal();
        if (typeof loadDonations === "function") loadDonations();
        if (typeof refreshDashboard === "function") refreshDashboard();
    } else {
        showAlert("authAlert", res.body.message || "Authentication failed", false);
    }
}

async function logoutUser() {
    await apiFetch("/api/auth/logout", { method: "POST" });
    localStorage.removeItem("foodbridge_token");
    await loadCurrentUser();
    if (typeof loadDonations === "function") loadDonations();
    if (typeof refreshDashboard === "function") refreshDashboard();
}

async function loadHomeStats() {
    if (!document.getElementById("homeStatsGrid")) return;
    const res = await apiFetch("/api/admin/summary");
    if (res.ok && res.body.success) {
        const d = res.body.data;
        document.getElementById("kpiActiveDonations").textContent = d.active_donations;
        document.getElementById("kpiVerifiedNgos").textContent = d.verified_ngos;
        document.getElementById("kpiTotalServings").textContent = d.total_servings;
        document.getElementById("kpiWorkflowEvents").textContent = d.workflow_events;
    }
}

let lastAiSuggestedCategory = "";

async function runAISuggest() {
    const title = document.getElementById("donTitle")?.value.trim();
    if (!title) {
        showAlert("donationFormAlert", "Enter a food title first so AI RAG can suggest metadata.", false);
        return;
    }
    const description = document.getElementById("donDesc")?.value.trim() || "";
    const storage_note = document.getElementById("donStorage")?.value.trim() || "";

    const res = await apiFetch("/api/ai/suggest-category", {
        method: "POST",
        body: JSON.stringify({ title, description, storage_note }),
    });
    if (!res.ok || !res.body.success) {
        showAlert("donationFormAlert", res.body.message || "AI suggestion failed", false);
        return;
    }
    const s = res.body.data;
    lastAiSuggestedCategory = s.suggested_category;
    document.getElementById("donCategory").value = s.suggested_category;
    document.getElementById("donExpiry").value = s.recommended_expiry_hours;
    document.getElementById("donStorage").value = s.suggested_storage_note;
    if (!description && s.suggested_description) {
        document.getElementById("donDesc").value = s.suggested_description;
    }

    const box = document.getElementById("aiSuggestBox");
    const sourcesHtml = (s.rag_sources || [])
        .map((src) => `<div class="rag-chunk"><strong>${escapeHtml(src.title)}</strong> (sim: ${src.score}): ${escapeHtml(src.content)}</div>`)
        .join("");
    box.innerHTML = `
        <strong>AI RAG Suggestion:</strong> Category <em>${escapeHtml(s.suggested_category)}</em>,
        recommended window <em>${s.recommended_expiry_hours}h</em>.<br>
        <span style="color: var(--warning);">${escapeHtml(s.safety_disclaimer)}</span>
        <div class="rag-sources">${sourcesHtml}</div>
    `;
    box.classList.remove("hidden");
}

async function submitDonation(event) {
    event.preventDefault();
    if (!currentUser || (currentUser.role !== "donor" && currentUser.role !== "admin")) {
        showAlert("donationFormAlert", "Please sign in as a Donor or Admin to publish a donation.", false);
        openAuthModal();
        return;
    }
    const payload = {
        title: document.getElementById("donTitle").value.trim(),
        description: document.getElementById("donDesc").value.trim(),
        category: document.getElementById("donCategory").value,
        ai_suggested_category: lastAiSuggestedCategory,
        ai_confirmed: true,
        expiry_hours: Number(document.getElementById("donExpiry").value),
        quantity: Number(document.getElementById("donQty").value),
        unit: document.getElementById("donUnit").value.trim(),
        address: document.getElementById("donAddress").value.trim(),
        city: document.getElementById("donCity").value.trim(),
        storage_note: document.getElementById("donStorage").value.trim(),
        donor_safety_confirmed: document.getElementById("donSafetyConfirm").checked,
    };

    const res = await apiFetch("/api/donations", {
        method: "POST",
        body: JSON.stringify(payload),
    });
    if (res.ok && res.body.success) {
        showAlert("donationFormAlert", "Donation published & n8n automation event recorded!", true);
        document.getElementById("createDonationForm").reset();
        document.getElementById("aiSuggestBox")?.classList.add("hidden");
        loadDonations();
    } else {
        showAlert("donationFormAlert", res.body.message || "Could not publish donation", false);
    }
}

async function loadDonations() {
    const listEl = document.getElementById("donationsList");
    if (!listEl) return;

    const params = new URLSearchParams();
    const q = document.getElementById("filterSearch")?.value.trim();
    const cat = document.getElementById("filterCategory")?.value;
    const status = document.getElementById("filterStatus")?.value;
    if (q) params.set("q", q);
    if (cat) params.set("category", cat);
    if (status) params.set("status", status);

    const res = await apiFetch(`/api/donations?${params.toString()}`);
    if (!res.ok || !res.body.success) {
        listEl.innerHTML = `<p class="alert alert-error">Failed to load donations.</p>`;
        return;
    }

    const items = res.body.data || [];
    if (!items.length) {
        listEl.innerHTML = `<p style="color: var(--muted);">No donations match your filters.</p>`;
        return;
    }

    listEl.innerHTML = items
        .map((d) => {
            const canRequest =
                currentUser &&
                (currentUser.role === "ngo" || currentUser.role === "admin") &&
                (d.status === "Available" || d.status === "Requested");
            return `
            <div class="card">
                <div style="display:flex; justify-content:space-between; align-items:start; gap:10px;">
                    <h3>${escapeHtml(d.title)}</h3>
                    ${statusBadge(d.status)}
                </div>
                <p style="font-size:14px; color:var(--muted);">${escapeHtml(d.description || "No description")}</p>
                <div class="donation-meta">
                    <span><strong>Category:</strong> ${escapeHtml(d.category)}</span>
                    <span><strong>Qty:</strong> ${d.quantity} ${escapeHtml(d.unit)} (${d.servings} servings)</span>
                    <span><strong>City:</strong> ${escapeHtml(d.city)}</span>
                    <span><strong>Time left:</strong> ${d.hours_remaining}h</span>
                </div>
                <div style="font-size:12px; color:var(--muted); margin-bottom:10px;">
                    Storage: ${escapeHtml(d.storage_note)}
                </div>
                <div style="display:flex; gap:8px; flex-wrap:wrap;">
                    ${canRequest ? `<button class="btn-sm" onclick="requestDonationItem(${d.id}, ${d.quantity})">Request Donation</button>` : ""}
                    <a href="/dashboard?donation=${d.id}" class="btn btn-secondary btn-sm">View Smart NGO Matches</a>
                </div>
            </div>`;
        })
        .join("");
}

async function requestDonationItem(donationId, maxQty) {
    const res = await apiFetch(`/api/donations/${donationId}/requests`, {
        method: "POST",
        body: JSON.stringify({
            requested_quantity: maxQty,
            estimated_pickup_minutes: 30,
            message: "Verified NGO team ready for timely pickup.",
        }),
    });
    if (res.ok && res.body.success) {
        showAlert("donationsActionAlert", "Donation requested! Donor has been notified.", true);
        loadDonations();
    } else {
        showAlert("donationsActionAlert", res.body.message || "Request failed.", false);
    }
}

document.addEventListener("DOMContentLoaded", async () => {
    await loadCurrentUser();
    loadHomeStats();
    loadDonations();
});
