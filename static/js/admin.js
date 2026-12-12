let adminChartInst = null;

async function loadAdminDashboard() {
    const user = await fbLoadUser();
    const gate = document.getElementById("admAuthGate");
    if (!user || user.role !== "admin") {
        gate?.classList.remove("d-none");
        return;
    }
    gate?.classList.add("d-none");

    const [sumRes, ngoRes, userRes, compRes, auditRes, n8nRes] = await Promise.all([
        fbApi("/api/v1/admin/summary"),
        fbApi("/api/v1/ngos"),
        fbApi("/api/v1/admin/users"),
        fbApi("/api/v1/complaints"),
        fbApi("/api/v1/admin/audit-logs"),
        fbApi("/api/v1/automation/events"),
    ]);

    if (sumRes.ok && sumRes.body.success) {
        const s = sumRes.body.data;
        document.getElementById("aKpiUsers").textContent = s.total_users;
        document.getElementById("aKpiPendNgo").textContent = s.pending_ngos;
        document.getElementById("aKpiPendDonor").textContent = s.pending_donors;
        document.getElementById("aKpiActive").textContent = s.active_donations;
        document.getElementById("aKpiComp").textContent = s.open_complaints;

        const cats = s.category_breakdown || {};
        const categoryNames = Object.keys(cats);
        const chartWrap = document.getElementById("adminChartWrap");
        const chartEmpty = document.getElementById("adminChartEmpty");
        chartWrap?.classList.toggle("d-none", categoryNames.length === 0);
        chartEmpty?.classList.toggle("d-none", categoryNames.length > 0);
        if (adminChartInst) {
            adminChartInst.destroy();
            adminChartInst = null;
        }
        const ctx = document.getElementById("adminChart")?.getContext("2d");
        if (ctx && categoryNames.length > 0) {
            const colors = ["#15803d", "#0f172a", "#0284c7", "#d97706", "#7c3aed"];
            adminChartInst = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: categoryNames,
                    datasets: [{
                        label: "Donation listings",
                        data: categoryNames.map((name) => cats[name]),
                        backgroundColor: categoryNames.map((_, index) => colors[index % colors.length]),
                        borderRadius: 5,
                        maxBarThickness: 30,
                    }],
                },
                options: {
                    indexAxis: "y",
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false } },
                    scales: {
                        x: { beginAtZero: true, ticks: { precision: 0 } },
                        y: { grid: { display: false } },
                    },
                },
            });
        }
    }

    const ngos = ngoRes.ok && ngoRes.body.success ? ngoRes.body.data : [];
    document.getElementById("admNgoTable").innerHTML = ngos.map((n) => `
        <tr>
            <td><strong>${fbEsc(n.organization_name)}</strong></td>
            <td>${fbEsc(n.city)}</td>
            <td>${fbStatusBadge(n.verification_status)}</td>
            <td>
                ${n.verification_status !== "verified" ? `<button class="btn btn-sm btn-fb me-1" onclick="admVerifyNgo(${n.id}, 'verified')">Approve</button>` : ""}
                ${n.verification_status !== "rejected" ? `<button class="btn btn-sm btn-outline-danger" onclick="admVerifyNgo(${n.id}, 'rejected')">Reject</button>` : ""}
            </td>
        </tr>`).join("");

    const users = userRes.ok && userRes.body.success ? userRes.body.data : [];
    const donorQueue = users.filter((u) => u.donor_profile && u.donor_profile.verification_status !== "verified");
    document.getElementById("admDonorTable").innerHTML = donorQueue.length
        ? donorQueue.map((u) => `
            <tr>
                <td>${fbEsc(u.full_name)}</td>
                <td>${fbEsc(u.donor_profile.business_name)}</td>
                <td>${fbEsc(u.donor_profile.city)}</td>
                <td>${fbStatusBadge(u.donor_profile.verification_status)}</td>
                <td>
                    ${u.donor_profile.verification_status !== "verified" ? `<button class="btn btn-sm btn-fb me-1" onclick="admVerifyDonor(${u.donor_profile.id}, 'verified')">Approve</button>` : ""}
                    ${u.donor_profile.verification_status !== "rejected" ? `<button class="btn btn-sm btn-outline-danger" onclick="admVerifyDonor(${u.donor_profile.id}, 'rejected')">Reject</button>` : ""}
                </td>
            </tr>`).join("")
        : `<tr><td colspan="5" class="text-secondary">No donor verification requests.</td></tr>`;
    document.getElementById("admUserTable").innerHTML = users.map((u) => `
        <tr>
            <td>${fbEsc(u.full_name)}</td>
            <td>${fbEsc(u.email)}</td>
            <td><span class="badge text-bg-light border">${fbEsc(u.role)}</span></td>
            <td>${u.is_suspended ? `<span class="badge text-bg-danger">Suspended</span>` : `<span class="badge text-bg-success">Active</span>`}</td>
            <td>
                ${u.role !== "admin" ? `<button class="btn btn-sm btn-outline-secondary" onclick="toggleSuspend(${u.id}, ${!u.is_suspended})">${u.is_suspended ? "Reactivate" : "Suspend"}</button>` : "-"}
            </td>
        </tr>`).join("");

    const comps = compRes.ok && compRes.body.success ? compRes.body.data : [];
    document.getElementById("admCompTable").innerHTML = comps.length
        ? comps.map((c) => `
            <tr>
                <td>${fbEsc(c.reporter_name)}</td>
                <td>${fbEsc(c.target_type)} #${c.target_id}</td>
                <td>${fbEsc(c.reason)}</td>
                <td>${fbStatusBadge(c.status)}</td>
                <td>${c.status === "Open" ? `<button class="btn btn-sm btn-fb" onclick="resolveComp(${c.id})">Resolve</button>` : fbEsc(c.resolution_note)}</td>
            </tr>`).join("")
        : `<tr><td colspan="5" class="text-secondary">No complaints logged.</td></tr>`;

    const audits = auditRes.ok && auditRes.body.success ? auditRes.body.data : [];
    document.getElementById("admAuditTable").innerHTML = audits.slice(0, 20).map((a) => `
        <tr>
            <td>${fbEsc(a.created_at.slice(0, 19).replace("T", " "))}</td>
            <td>${fbEsc(a.actor_name)}</td>
            <td><code>${fbEsc(a.action)}</code></td>
            <td>${fbEsc(a.entity_type)} #${a.entity_id}</td>
            <td>${fbEsc(a.old_status)} &rarr; ${fbEsc(a.new_status)}</td>
            <td>${fbEsc(a.details)}</td>
        </tr>`).join("");

    const events = n8nRes.ok && n8nRes.body.success ? n8nRes.body.data : [];
    document.getElementById("admN8nList").innerHTML = events.length
        ? events.slice(0, 8).map((e) => `<div class="border-bottom py-1"><strong>${fbEsc(e.workflow_name)}</strong> (${fbEsc(e.event_type)}) — ${fbStatusBadge(e.delivery_status)}</div>`).join("")
        : `<p class="text-secondary mb-0">No workflow events yet.</p>`;

    await loadAiUsageLogs();
}

async function admVerifyNgo(id, status) {
    const res = await fbApi(`/api/v1/admin/ngos/${id}/verify`, {
        method: "PATCH",
        body: JSON.stringify({ verification_status: status }),
    });
    fbAlert("admVerifyAlert", res.body.message, res.ok && res.body.success);
    loadAdminDashboard();
}

async function admVerifyDonor(profileId, status) {
    const res = await fbApi(`/api/v1/admin/donors/${profileId}/verify`, {
        method: "PATCH",
        body: JSON.stringify({ verification_status: status }),
    });
    fbAlert("admVerifyAlert", res.body.message, res.ok && res.body.success);
    loadAdminDashboard();
}

async function toggleSuspend(uid, suspend) {
    const res = await fbApi(`/api/v1/admin/users/${uid}/suspend`, {
        method: "PATCH",
        body: JSON.stringify({ is_suspended: suspend }),
    });
    fbAlert("admVerifyAlert", res.body.message, res.ok && res.body.success);
    loadAdminDashboard();
}

async function resolveComp(id) {
    const res = await fbApi(`/api/v1/admin/complaints/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "Resolved", resolution_note: "Reviewed and addressed by admin." }),
    });
    loadAdminDashboard();
}

async function askOpenClaw(e) {
    e.preventDefault();
    const q = document.getElementById("ocPrompt").value.trim();
    const res = await fbApi("/api/v1/ai/openclaw", { method: "POST", body: JSON.stringify({ question: q }) });
    if (res.ok && res.body.success) {
        const d = res.body.data;
        document.getElementById("ocOutput").innerHTML = `
            <div class="alert alert-light border mt-2" style="white-space:pre-line;">
                <strong>Tools Used:</strong> ${fbEsc(d.executed_tools.join(", "))}<br><br>${fbEsc(d.answer)}
            </div>`;
    }
}

async function runAdminExpirySweep() {
    await fbApi("/api/v1/admin/run-expiry-check", { method: "POST" });
    loadAdminDashboard();
}

async function loadAiUsageLogs() {
    const params = new URLSearchParams();
    const q = document.getElementById("logSearch")?.value.trim();
    const tool = document.getElementById("logTool")?.value;
    const from = document.getElementById("logFrom")?.value;
    const to = document.getElementById("logTo")?.value;
    if (q) params.set("q", q);
    if (tool) params.set("tool", tool);
    if (from) params.set("date_from", from);
    if (to) params.set("date_to", to);

    const res = await fbApi(`/api/v1/ai/usage-logs?${params.toString()}`);
    if (!res.ok || !res.body.success) return;
    const rows = res.body.data || [];
    document.getElementById("admAiLogTable").innerHTML = rows.length
        ? rows.map((r) => `
            <tr>
                <td><strong>${fbEsc(r.tool_name)}</strong></td>
                <td class="small">${fbEsc(r.timestamp.slice(0, 16).replace("T", " "))}</td>
                <td>${fbEsc(r.task_performed)}</td>
                <td class="small">${fbEsc(r.where_used)}</td>
                <td class="small">${fbEsc(r.developer_changes)}<br><em>Val:</em> ${fbEsc(r.validation_performed)}</td>
                <td class="small">${fbEsc(r.decision_reason)}</td>
                <td>${fbStatusBadge(r.test_results)}</td>
            </tr>`).join("")
        : `<tr><td colspan="7" class="text-secondary">No AI usage log records match filter.</td></tr>`;
}

document.addEventListener("DOMContentLoaded", loadAdminDashboard);
