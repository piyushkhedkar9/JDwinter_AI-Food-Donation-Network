let donorChartInst = null;
let donorMapInst = null;
let donorMarker = null;
let lastDonorAiCat = "";

async function loadDonorDashboard() {
    const user = await fbLoadUser();
    const gate = document.getElementById("donorAuthGate");
    if (!user || (user.role !== "donor" && user.role !== "admin")) {
        gate?.classList.remove("d-none");
        return;
    }
    gate?.classList.add("d-none");

    // Populate profile fields
    document.getElementById("pName").value = user.full_name || "";
    document.getElementById("pPhone").value = user.phone || "";
    if (user.donor_profile) {
        document.getElementById("pBiz").value = user.donor_profile.business_name || "";
        document.getElementById("pType").value = user.donor_profile.donor_type || "Restaurant";
        document.getElementById("pAddr").value = user.donor_profile.address || "";
        document.getElementById("pCity").value = user.donor_profile.city || "";
        document.getElementById("cAddress").value = user.donor_profile.address || "";
        document.getElementById("cCity").value = user.donor_profile.city || "Nagpur";
    }

    const [donRes, reqRes, pickRes] = await Promise.all([
        fbApi("/api/v1/donations?mine=1"),
        fbApi("/api/v1/requests/my"),
        fbApi("/api/v1/pickups"),
    ]);

    const donations = donRes.ok && donRes.body.success ? donRes.body.data : [];
    const reqs = reqRes.ok && reqRes.body.success ? reqRes.body.data : [];
    const pickups = pickRes.ok && pickRes.body.success ? pickRes.body.data : [];

    document.getElementById("dKpiTotal").textContent = donations.length;
    document.getElementById("dKpiActive").textContent = donations.filter((d) => ["Available", "Requested", "Accepted", "Pickup Scheduled"].includes(d.status)).length;
    document.getElementById("dKpiReq").textContent = reqs.filter((r) => r.status === "Pending").length;
    document.getElementById("dKpiServings").textContent = donations.reduce((acc, d) => acc + (d.servings || 0), 0);

    // Chart
    const catCounts = {};
    donations.forEach((d) => { catCounts[d.category] = (catCounts[d.category] || 0) + 1; });
    const ctx = document.getElementById("donorChart")?.getContext("2d");
    if (ctx) {
        if (donorChartInst) donorChartInst.destroy();
        donorChartInst = new Chart(ctx, {
            type: "bar",
            data: {
                labels: Object.keys(catCounts).length ? Object.keys(catCounts) : ["No Donations"],
                datasets: [{ label: "Donations", data: Object.values(catCounts).length ? Object.values(catCounts) : [0], backgroundColor: "#15803d" }],
            },
            options: { responsive: true, plugins: { legend: { display: false } } },
        });
    }

    // Donations table
    document.getElementById("donorDonationsTable").innerHTML = donations.length
        ? donations.map((d) => `
            <tr>
                <td><strong>${fbEsc(d.title)}</strong></td>
                <td>${fbEsc(d.category)}</td>
                <td>${d.quantity} ${fbEsc(d.unit)} (${d.servings})</td>
                <td>${fbStatusBadge(d.status)}</td>
                <td>${d.hours_remaining}h</td>
                <td class="d-flex gap-1 flex-wrap">
                    <button class="btn btn-xs btn-sm btn-outline-fb" onclick="viewDonorMatches(${d.id})">AI Matches</button>
                    ${["Available", "Requested"].includes(d.status) ? `<button class="btn btn-sm btn-outline-secondary" onclick="quickEditQty(${d.id}, ${d.quantity})">Edit Qty</button>` : ""}
                    ${["Available", "Cancelled", "Expired"].includes(d.status) ? `<button class="btn btn-sm btn-outline-danger" onclick="removeDonorDonation(${d.id})">Delete</button>` : ""}
                </td>
            </tr>`).join("")
        : `<tr><td colspan="6" class="text-secondary">No donations published yet.</td></tr>`;

    // Requests table
    document.getElementById("donorReqTable").innerHTML = reqs.length
        ? reqs.map((r) => `
            <tr>
                <td>${fbEsc(r.donation_title)}</td>
                <td>${fbEsc(r.receiver_name)}</td>
                <td>${r.requested_quantity}</td>
                <td>${r.estimated_pickup_minutes} min</td>
                <td>${fbStatusBadge(r.status)}</td>
                <td>
                    ${r.status === "Pending"
                        ? `<button class="btn btn-sm btn-fb me-1" onclick="donorDecideReq(${r.id}, 'accept')">Accept</button>
                           <button class="btn btn-sm btn-outline-danger" onclick="donorDecideReq(${r.id}, 'reject')">Reject</button>`
                        : (r.pickup_code ? `Code: <strong>${fbEsc(r.pickup_code)}</strong>` : "-")}
                </td>
            </tr>`).join("")
        : `<tr><td colspan="6" class="text-secondary">No NGO requests yet.</td></tr>`;

    // Pickups table
    document.getElementById("donorPickupsTable").innerHTML = pickups.length
        ? pickups.map((p) => `
            <tr>
                <td>${fbEsc(p.donation_title)}</td>
                <td>${fbEsc(p.ngo_name)}</td>
                <td>${fbEsc(p.volunteer_name)}</td>
                <td><strong>${fbEsc(p.pickup_code)}</strong></td>
                <td>${fbStatusBadge(p.status)}</td>
            </tr>`).join("")
        : `<tr><td colspan="5" class="text-secondary">No active pickups scheduled.</td></tr>`;

    await fbLoadNotifications("donorNotesBox");
    initDonorMap();
}

function initDonorMap() {
    const el = document.getElementById("donorPickMap");
    if (!el || donorMapInst) return;
    donorMapInst = L.map(el).setView([21.1425, 79.0607], 12);
    fbAddTileLayerWithFallback(donorMapInst, el);
    donorMarker = L.marker([21.1425, 79.0607]).addTo(donorMapInst);
    donorMapInst.on("click", (e) => {
        document.getElementById("cLat").value = e.latlng.lat.toFixed(6);
        document.getElementById("cLng").value = e.latlng.lng.toFixed(6);
        donorMarker.setLatLng(e.latlng);
    });
    window.addEventListener("resize", () => donorMapInst?.invalidateSize({ pan: false }));
    window.setTimeout(() => donorMapInst?.invalidateSize({ pan: false }), 120);
}

async function donorAiSuggest() {
    const title = document.getElementById("cTitle").value.trim();
    if (!title) { fbAlert("createAlert", "Enter a food title first.", false); return; }
    const res = await fbApi("/api/v1/ai/suggest-category", {
        method: "POST",
        body: JSON.stringify({
            title,
            description: document.getElementById("cDesc").value.trim(),
            storage_note: document.getElementById("cStorage").value.trim(),
        }),
    });
    if (res.ok && res.body.success) {
        const s = res.body.data;
        lastDonorAiCat = s.suggested_category;
        document.getElementById("cCat").value = s.suggested_category;
        document.getElementById("cExpiry").value = s.recommended_expiry_hours;
        document.getElementById("cStorage").value = s.suggested_storage_note;
        if (!document.getElementById("cDesc").value.trim()) {
            document.getElementById("cDesc").value = s.suggested_description;
        }
        const box = document.getElementById("cAiBox");
        box.className = "col-12 alert alert-success py-2 small mb-0";
        box.innerHTML = `<strong>AI Recommendation:</strong> ${fbEsc(s.suggested_category)} (${s.recommended_expiry_hours}h window). ${fbEsc(s.safety_disclaimer)}`;
        box.classList.remove("d-none");
    }
}

async function submitDonorDonation(e) {
    e.preventDefault();
    let imageUrl = "";
    const fileInput = document.getElementById("cImage");
    if (fileInput?.files?.length) {
        const fd = new FormData();
        fd.append("image", fileInput.files[0]);
        const upRes = await fbApi("/api/v1/donations/uploads/image", { method: "POST", body: fd });
        if (!upRes.ok || !upRes.body.success) {
            fbAlert("createAlert", upRes.body.message || "Image upload failed.", false);
            return;
        }
        imageUrl = upRes.body.data.image_url;
    }

    const res = await fbApi("/api/v1/donations", {
        method: "POST",
        body: JSON.stringify({
            title: document.getElementById("cTitle").value.trim(),
            description: document.getElementById("cDesc").value.trim(),
            category: document.getElementById("cCat").value,
            ai_suggested_category: lastDonorAiCat,
            quantity: Number(document.getElementById("cQty").value),
            unit: document.getElementById("cUnit").value.trim(),
            servings: Number(document.getElementById("cServings").value),
            expiry_hours: Number(document.getElementById("cExpiry").value),
            allergen_info: document.getElementById("cAllergen").value.trim(),
            storage_note: document.getElementById("cStorage").value.trim(),
            address: document.getElementById("cAddress").value.trim(),
            city: document.getElementById("cCity").value.trim(),
            latitude: document.getElementById("cLat").value,
            longitude: document.getElementById("cLng").value,
            image_url: imageUrl,
            donor_safety_confirmed: document.getElementById("cSafety").checked,
        }),
    });
    fbAlert("createAlert", res.body.message, res.ok && res.body.success);
    if (res.ok && res.body.success) {
        document.getElementById("donorCreateForm").reset();
        loadDonorDashboard();
    }
}

async function viewDonorMatches(donationId) {
    const res = await fbApi(`/api/v1/donations/${donationId}/matches`);
    const box = document.getElementById("donorMatchModalBox");
    if (!res.ok || !res.body.success) return;
    const matches = res.body.data.matches || [];
    box.innerHTML = `<h3 class="h6 fw-bold mb-2">AI Matching Agent Recommendations for #${donationId}</h3>` +
        (matches.length
            ? matches.map((m, i) => `<div class="border-top py-2 small"><strong>#${i + 1} ${fbEsc(m.ngo)}</strong> — Score: <strong>${m.score}/100</strong> (${fbEsc(m.reasons.join("; "))})</div>`).join("")
            : `<p class="small text-secondary mb-0">No verified NGOs found.</p>`);
    box.classList.remove("d-none");
}

async function quickEditQty(id, currentQty) {
    const val = prompt("Enter updated quantity:", currentQty);
    if (!val) return;
    const res = await fbApi(`/api/v1/donations/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity: Number(val), servings: Number(val) }),
    });
    fbAlert("myDonationsAlert", res.body.message, res.ok && res.body.success);
    loadDonorDashboard();
}

async function removeDonorDonation(id) {
    const res = await fbApi(`/api/v1/donations/${id}`, { method: "DELETE" });
    fbAlert("myDonationsAlert", res.body.message, res.ok && res.body.success);
    loadDonorDashboard();
}

async function donorDecideReq(reqId, action) {
    const res = await fbApi(`/api/v1/requests/${reqId}`, {
        method: "PATCH",
        body: JSON.stringify({ action }),
    });
    fbAlert("donorReqAlert", res.body.message, res.ok && res.body.success);
    loadDonorDashboard();
}

async function markDonorNotesRead() {
    await fbApi("/api/v1/notifications/read", { method: "POST" });
    fbLoadNotifications("donorNotesBox");
}

async function saveDonorProfile(e) {
    e.preventDefault();
    const res = await fbApi("/api/v1/users/profile", {
        method: "PATCH",
        body: JSON.stringify({
            full_name: document.getElementById("pName").value.trim(),
            phone: document.getElementById("pPhone").value.trim(),
            business_name: document.getElementById("pBiz").value.trim(),
            donor_type: document.getElementById("pType").value,
            address: document.getElementById("pAddr").value.trim(),
            city: document.getElementById("pCity").value.trim(),
        }),
    });
    fbAlert("donorProfAlert", res.body.message, res.ok && res.body.success);
}

document.addEventListener("DOMContentLoaded", loadDonorDashboard);
