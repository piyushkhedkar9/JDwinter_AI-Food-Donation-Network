let ngoMap = null;
let ngoMarkerLayer = null;
let ngoLat = 21.1458;
let ngoLng = 79.0882;

async function loadNgoDashboard() {
    const user = await fbLoadUser();
    const gate = document.getElementById("ngoAuthGate");
    if (!user || (user.role !== "ngo" && user.role !== "admin")) {
        gate?.classList.remove("d-none");
        return;
    }
    gate?.classList.add("d-none");

    const banner = document.getElementById("ngoVerBanner");
    if (user.organization) {
        const st = user.organization.verification_status;
        banner.textContent = `Organization: ${user.organization.organization_name} — Verification Status: ${st.toUpperCase()}`;
        banner.className = `alert ${st === "verified" ? "alert-success" : "alert-warning"} py-2 small`;
        banner.classList.remove("d-none");
        if (user.organization.latitude && user.organization.longitude) {
            ngoLat = user.organization.latitude;
            ngoLng = user.organization.longitude;
        }
        document.getElementById("npOrg").value = user.organization.organization_name || "";
        document.getElementById("npAddr").value = user.organization.address || "";
        document.getElementById("npCity").value = user.organization.city || "";
    }
    if (user.ngo_profile) {
        document.getElementById("npNeeds").value = user.ngo_profile.food_needs || "";
        document.getElementById("npCap").value = user.ngo_profile.capacity_servings || 60;
        document.getElementById("nKpiCap").textContent = user.ngo_profile.capacity_servings || 60;
    }

    await Promise.all([loadNgoDonations(), loadNgoRequests(), loadNgoBeneficiariesAndDistributions()]);
}

function ngoFilterNearMe() {
    fbGetCurrentPosition((pos) => {
        ngoLat = pos.coords.latitude;
        ngoLng = pos.coords.longitude;
        loadNgoDonations();
    }, (message) => fbAlert("ngoActionAlert", message, false));
}

async function loadNgoDonations() {
    const params = new URLSearchParams({ lat: ngoLat, lng: ngoLng });
    const q = document.getElementById("nSearch")?.value.trim();
    const cat = document.getElementById("nCat")?.value;
    const maxKm = document.getElementById("nMaxKm")?.value;
    if (q) params.set("q", q);
    if (cat) params.set("category", cat);
    if (maxKm) params.set("max_km", maxKm);

    const res = await fbApi(`/api/v1/donations?${params.toString()}`);
    if (!res.ok || !res.body.success) return;
    const items = res.body.data || [];
    const avail = items.filter((d) => ["Available", "Requested"].includes(d.status));
    document.getElementById("nKpiAvail").textContent = avail.length;

    const listEl = document.getElementById("ngoDonationsList");
    listEl.innerHTML = avail.length
        ? avail.map((d) => `
            <div class="border rounded p-2">
                <div class="d-flex justify-content-between align-items-center">
                    <strong class="small">${fbEsc(d.title)}</strong>
                    ${fbStatusBadge(d.status)}
                </div>
                <div class="small text-secondary my-1">
                    ${fbEsc(d.category)} | ${d.servings} servings | ${fbEsc(d.city)}
                    ${d.distance_km !== null && d.distance_km !== undefined ? `(${d.distance_km} km away)` : ""}
                    | ${d.hours_remaining}h left
                </div>
                <button class="btn btn-sm btn-fb" onclick="submitNgoRequest(${d.id}, ${d.quantity})">Request Donation</button>
            </div>`).join("")
        : `<p class="small text-secondary mb-0">No available donations matching filters.</p>`;

    const mapEl = document.getElementById("ngoMap");
    if (mapEl) {
        if (!ngoMap) {
            ngoMap = L.map(mapEl).setView([ngoLat, ngoLng], 12);
            fbAddTileLayerWithFallback(ngoMap, mapEl);
            ngoMarkerLayer = L.layerGroup().addTo(ngoMap);
            window.addEventListener("resize", () => ngoMap?.invalidateSize({ pan: false }));
        }
        ngoMarkerLayer.clearLayers();
        avail.forEach((d) => {
            if (d.latitude && d.longitude) {
                L.marker([d.latitude, d.longitude]).addTo(ngoMarkerLayer)
                    .bindPopup(`<strong>${fbEsc(d.title)}</strong><br>${d.servings} servings`);
            }
        });
        window.setTimeout(() => ngoMap?.invalidateSize({ pan: false }), 120);
    }
}

async function submitNgoRequest(donationId, qty) {
    const res = await fbApi(`/api/v1/donations/${donationId}/requests`, {
        method: "POST",
        body: JSON.stringify({ requested_quantity: qty, estimated_pickup_minutes: 30, message: "NGO collection team ready." }),
    });
    fbAlert("ngoActionAlert", res.body.message, res.ok && res.body.success);
    loadNgoDashboard();
}

async function loadNgoRequests() {
    const res = await fbApi("/api/v1/requests/my");
    if (!res.ok || !res.body.success) return;
    const reqs = res.body.data || [];
    document.getElementById("nKpiReqs").textContent = reqs.length;

    document.getElementById("ngoReqTable").innerHTML = reqs.length
        ? reqs.map((r) => `
            <tr>
                <td><strong>${fbEsc(r.donation_title)}</strong></td>
                <td>${r.requested_quantity}</td>
                <td>${fbStatusBadge(r.status)}</td>
                <td>${fbStatusBadge(r.donation_status)}</td>
                <td class="small">
                    ${r.status === "Accepted"
                        ? `Code: <strong>${fbEsc(r.pickup_code)}</strong><br>${fbEsc(r.pickup_address)} (${fbEsc(r.donor_phone)})`
                        : "Hidden until accepted"}
                </td>
                <td>
                    ${r.status === "Pending" ? `<button class="btn btn-sm btn-outline-danger" onclick="cancelNgoReq(${r.id})">Cancel</button>` : ""}
                    ${r.status === "Accepted" && r.donation_status === "Accepted" ? `<button class="btn btn-sm btn-fb" onclick="ngoUpdateDonation(${r.donation_id}, 'Collected', '${fbEsc(r.pickup_code)}')">Confirm Pickup</button>` : ""}
                    ${r.status === "Accepted" && r.donation_status === "Collected" ? `<button class="btn btn-sm btn-fb" onclick="ngoUpdateDonation(${r.donation_id}, 'Completed')">Confirm Distribution</button>` : ""}
                </td>
            </tr>`).join("")
        : `<tr><td colspan="6" class="text-secondary">No requests submitted yet.</td></tr>`;
}

async function cancelNgoReq(reqId) {
    const res = await fbApi(`/api/v1/requests/${reqId}`, { method: "PATCH", body: JSON.stringify({ action: "cancel" }) });
    fbAlert("ngoReqAlert", res.body.message, res.ok && res.body.success);
    loadNgoRequests();
}

async function ngoUpdateDonation(donationId, status, pickupCode = "") {
    const res = await fbApi(`/api/v1/donations/${donationId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status, pickup_code: pickupCode }),
    });
    fbAlert("ngoReqAlert", res.body.message, res.ok && res.body.success);
    loadNgoDashboard();
}

async function loadNgoBeneficiariesAndDistributions() {
    const [bRes, dRes] = await Promise.all([fbApi("/api/v1/beneficiaries"), fbApi("/api/v1/distributions")]);
    const bens = bRes.ok && bRes.body.success ? bRes.body.data : [];
    const dists = dRes.ok && dRes.body.success ? dRes.body.data : [];

    document.getElementById("nKpiServed").textContent = dists.reduce((a, x) => a + (x.beneficiaries_served || 0), 0);
    document.getElementById("benList").innerHTML = bens.length
        ? bens.map((b) => `<div class="border-bottom py-1 small"><strong>${fbEsc(b.group_name)}</strong> (${b.people_count} people) — ${fbEsc(b.location)}</div>`).join("")
        : `<p class="small text-secondary mb-0">No beneficiary groups registered.</p>`;
    document.getElementById("distList").innerHTML = dists.length
        ? dists.map((d) => `<div class="border-bottom py-1 small"><strong>${fbEsc(d.donation_title)}</strong> — ${d.beneficiaries_served} served (${fbEsc(d.notes)})</div>`).join("")
        : `<p class="small text-secondary mb-0">No completed distributions logged yet.</p>`;
}

async function addBeneficiaryGroup(e) {
    e.preventDefault();
    const res = await fbApi("/api/v1/beneficiaries", {
        method: "POST",
        body: JSON.stringify({
            group_name: document.getElementById("bName").value.trim(),
            location: document.getElementById("bLoc").value.trim(),
            people_count: Number(document.getElementById("bCount").value),
            dietary_notes: document.getElementById("bNotes").value.trim(),
        }),
    });
    fbAlert("benAlert", res.body.message, res.ok && res.body.success);
    loadNgoBeneficiariesAndDistributions();
}

async function askNgoRag(e) {
    e.preventDefault();
    const q = document.getElementById("ngoRagQ").value.trim();
    const res = await fbApi("/api/v1/ai/rag-query", { method: "POST", body: JSON.stringify({ question: q }) });
    if (!res.ok || !res.body.success) return;
    const d = res.body.data;
    document.getElementById("ngoRagOut").innerHTML = `
        <div class="alert alert-light border small" style="white-space:pre-line;">${fbEsc(d.answer)}</div>
        ${(d.sources || []).map((s) => `<div class="rag-citation"><strong>[${fbEsc(s.chunk_id)}] ${fbEsc(s.title)}</strong> (score: ${s.score})<br>${fbEsc(s.content)}</div>`).join("")}
    `;
}

async function saveNgoProfile(e) {
    e.preventDefault();
    const res = await fbApi("/api/v1/users/profile", {
        method: "PATCH",
        body: JSON.stringify({
            organization_name: document.getElementById("npOrg").value.trim(),
            food_needs: document.getElementById("npNeeds").value.trim(),
            capacity_servings: Number(document.getElementById("npCap").value),
            address: document.getElementById("npAddr").value.trim(),
            city: document.getElementById("npCity").value.trim(),
        }),
    });
    fbAlert("ngoProfAlert", res.body.message, res.ok && res.body.success);
    loadNgoDashboard();
}

document.addEventListener("DOMContentLoaded", loadNgoDashboard);
