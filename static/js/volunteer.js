let volMap = null;
let volMarkerLayer = null;

async function loadVolunteerDashboard() {
    const user = await fbLoadUser();
    const gate = document.getElementById("volAuthGate");
    if (!user || (user.role !== "volunteer" && user.role !== "admin")) {
        gate?.classList.remove("d-none");
        return;
    }
    gate?.classList.add("d-none");

    if (user.volunteer_profile) {
        document.getElementById("vpAvail").value = user.volunteer_profile.availability_status || "Available";
        document.getElementById("vpVeh").value = user.volunteer_profile.vehicle_type || "";
        document.getElementById("vpArea").value = user.volunteer_profile.service_area || "";
    }

    const res = await fbApi("/api/v1/pickups");
    const items = res.ok && res.body.success ? res.body.data : [];
    document.getElementById("vKpiTotal").textContent = items.length;
    document.getElementById("vKpiActive").textContent = items.filter((p) => ["Assigned", "On the Way", "Collected"].includes(p.status)).length;
    document.getElementById("vKpiDone").textContent = items.filter((p) => p.status === "Delivered").length;

    document.getElementById("volTable").innerHTML = items.length
        ? items.map((p) => `
            <tr>
                <td><strong>${fbEsc(p.donation_title)}</strong></td>
                <td class="small">${fbEsc(p.pickup_address)}<br>${fbEsc(p.donor_phone)}</td>
                <td class="small">${fbEsc(p.ngo_name)}<br>${fbEsc(p.ngo_address)}</td>
                <td><strong>${fbEsc(p.pickup_code)}</strong></td>
                <td>${fbStatusBadge(p.status)}</td>
                <td class="d-flex gap-1 flex-wrap">
                    ${!p.volunteer_id ? `<button class="btn btn-sm btn-outline-fb" onclick="claimPickup(${p.id})">Claim</button>` : ""}
                    ${p.status === "Assigned" ? `<button class="btn btn-sm btn-outline-secondary" onclick="volAdvance(${p.donation_id}, 'Pickup Scheduled')">Start Pickup</button>` : ""}
                    ${["Assigned", "On the Way"].includes(p.status) ? `<button class="btn btn-sm btn-fb" onclick="volAdvance(${p.donation_id}, 'Collected', '${fbEsc(p.pickup_code)}')">Confirm Pickup</button>` : ""}
                    ${p.status === "Collected" ? `<button class="btn btn-sm btn-fb" onclick="volAdvance(${p.donation_id}, 'Completed')">Confirm Delivery</button>` : ""}
                </td>
            </tr>`).join("")
        : `<tr><td colspan="6" class="text-secondary">No pickup assignments yet.</td></tr>`;

    const mapEl = document.getElementById("volMap");
    if (mapEl && !volMap) {
        volMap = L.map(mapEl).setView([21.1458, 79.0882], 12);
        fbAddTileLayerWithFallback(volMap, mapEl);
        volMarkerLayer = L.layerGroup().addTo(volMap);
        window.addEventListener("resize", () => volMap?.invalidateSize({ pan: false }));
    }
    if (volMap) {
        volMarkerLayer.clearLayers();
        items.forEach((p) => {
            if (p.pickup_lat && p.pickup_lng) {
                L.marker([p.pickup_lat, p.pickup_lng]).addTo(volMarkerLayer).bindPopup(`Pickup: ${fbEsc(p.donation_title)}`);
            }
            if (p.ngo_lat && p.ngo_lng) {
                L.circleMarker([p.ngo_lat, p.ngo_lng], { color: "#15803d", radius: 7 }).addTo(volMarkerLayer).bindPopup(`Drop-off: ${fbEsc(p.ngo_name)}`);
            }
        });
        window.setTimeout(() => volMap.invalidateSize({ pan: false }), 120);
    }
}

async function claimPickup(id) {
    const res = await fbApi(`/api/v1/pickups/${id}/claim`, { method: "POST" });
    fbAlert("volAlert", res.body.message, res.ok && res.body.success);
    loadVolunteerDashboard();
}

async function volAdvance(donationId, status, pickupCode = "") {
    const res = await fbApi(`/api/v1/donations/${donationId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status, pickup_code: pickupCode }),
    });
    fbAlert("volAlert", res.body.message, res.ok && res.body.success);
    loadVolunteerDashboard();
}

async function saveVolProfile(e) {
    e.preventDefault();
    const res = await fbApi("/api/v1/users/profile", {
        method: "PATCH",
        body: JSON.stringify({
            availability_status: document.getElementById("vpAvail").value,
            vehicle_type: document.getElementById("vpVeh").value.trim(),
            service_area: document.getElementById("vpArea").value.trim(),
        }),
    });
    fbAlert("volProfAlert", res.body.message, res.ok && res.body.success);
}

document.addEventListener("DOMContentLoaded", loadVolunteerDashboard);
