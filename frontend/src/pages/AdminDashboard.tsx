import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Badge, Button, EmptyState, Skeleton, Tabs, Toast } from "../components/ui";

export function AdminDashboard() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState("overview");
  const [toast, setToast] = useState<string | null>(null);

  const notify = (m: string) => {
    setToast(m);
    setTimeout(() => setToast(null), 3000);
  };

  const { data: summary, isLoading } = useQuery({
    queryKey: ["admin-summary"],
    enabled: user?.role === "admin",
    queryFn: async () => {
      const res = await apiRequest<any>("/api/v1/admin/summary");
      return res.data;
    },
  });

  const { data: ngos = [] } = useQuery({
    queryKey: ["admin-ngos"],
    enabled: user?.role === "admin",
    queryFn: async () => (await apiRequest<any[]>("/api/v1/ngos")).data || [],
  });

  const { data: users = [] } = useQuery({
    queryKey: ["admin-users"],
    enabled: user?.role === "admin",
    queryFn: async () => (await apiRequest<any[]>("/api/v1/admin/users")).data || [],
  });

  const { data: logs = [] } = useQuery({
    queryKey: ["admin-ai-logs"],
    enabled: user?.role === "admin",
    queryFn: async () => (await apiRequest<any[]>("/api/v1/ai/usage-logs")).data || [],
  });

  if (!user || user.role !== "admin") {
    return (
      <main className="fb-container" style={{ padding: "32px 16px" }}>
        <EmptyState title="Administrator access required" description="Please sign in with an Admin account." />
      </main>
    );
  }

  const verifyNgo = async (id: number, status: "verified" | "rejected") => {
    const res = await apiRequest(`/api/v1/admin/ngos/${id}/verify`, {
      method: "PATCH",
      body: JSON.stringify({ verification_status: status, note: `Admin ${status}` }),
    });
    notify(res.ok ? `NGO ${status}.` : res.error?.message || "Failed.");
    qc.invalidateQueries({ queryKey: ["admin-ngos"] });
    qc.invalidateQueries({ queryKey: ["admin-summary"] });
  };

  const verifyDonor = async (profileId: number, status: "verified" | "rejected") => {
    const res = await apiRequest(`/api/v1/admin/donors/${profileId}/verify`, {
      method: "PATCH",
      body: JSON.stringify({ verification_status: status, note: `Admin ${status}` }),
    });
    notify(res.ok ? `Donor ${status}.` : res.error?.message || "Failed.");
    qc.invalidateQueries({ queryKey: ["admin-users"] });
    qc.invalidateQueries({ queryKey: ["admin-summary"] });
  };

  return (
    <main className="fb-container" style={{ padding: "28px 16px" }}>
      <h1 style={{ fontSize: 24, margin: "0 0 16px" }}>Admin &amp; AI Governance</h1>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "overview", label: "Overview" },
          { id: "verify", label: "Verification Queue" },
          { id: "ai_logs", label: `AI Usage Logs (${logs.length})` },
        ]}
      />

      {tab === "overview" && (
        isLoading || !summary ? <Skeleton rows={3} /> : (
          <div className="fb-grid-4">
            <div className="fb-card"><div style={{ fontSize: 12, color: "var(--fb-muted)" }}>TOTAL USERS</div><div style={{ fontSize: 28, fontWeight: 700 }}>{summary.total_users}</div></div>
            <div className="fb-card"><div style={{ fontSize: 12, color: "var(--fb-muted)" }}>PENDING NGOS</div><div style={{ fontSize: 28, fontWeight: 700 }}>{summary.pending_ngos}</div></div>
            <div className="fb-card"><div style={{ fontSize: 12, color: "var(--fb-muted)" }}>PENDING DONORS</div><div style={{ fontSize: 28, fontWeight: 700 }}>{summary.pending_donors}</div></div>
            <div className="fb-card"><div style={{ fontSize: 12, color: "var(--fb-muted)" }}>ACTIVE DONATIONS</div><div style={{ fontSize: 28, fontWeight: 700 }}>{summary.active_donations}</div></div>
          </div>
        )
      )}

      {tab === "verify" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="fb-card fb-table-wrap">
            <h2 style={{ fontSize: 16, margin: "0 0 12px" }}>NGO Organizations</h2>
            <table className="fb-table">
              <thead><tr><th>Organization</th><th>City</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {ngos.map((n) => (
                  <tr key={n.id}>
                    <td><strong>{n.organization_name}</strong></td>
                    <td>{n.city}</td>
                    <td><Badge status={n.verification_status} /></td>
                    <td>
                      <div style={{ display: "flex", gap: 6 }}>
                        {n.verification_status !== "verified" && <Button size="sm" onClick={() => verifyNgo(n.id, "verified")}>Approve</Button>}
                        {n.verification_status !== "rejected" && <Button size="sm" variant="danger" onClick={() => verifyNgo(n.id, "rejected")}>Reject</Button>}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="fb-card fb-table-wrap">
            <h2 style={{ fontSize: 16, margin: "0 0 12px" }}>Donor Accounts</h2>
            <table className="fb-table">
              <thead><tr><th>Donor</th><th>Business</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {users.filter((u) => u.donor_profile).map((u) => (
                  <tr key={u.id}>
                    <td>{u.full_name}</td>
                    <td>{u.donor_profile.business_name}</td>
                    <td><Badge status={u.donor_profile.verification_status} /></td>
                    <td>
                      <div style={{ display: "flex", gap: 6 }}>
                        {u.donor_profile.verification_status !== "verified" && <Button size="sm" onClick={() => verifyDonor(u.donor_profile.id, "verified")}>Approve</Button>}
                        {u.donor_profile.verification_status !== "rejected" && <Button size="sm" variant="danger" onClick={() => verifyDonor(u.donor_profile.id, "rejected")}>Reject</Button>}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "ai_logs" && (
        <div className="fb-card fb-table-wrap">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <h2 style={{ fontSize: 16, margin: 0 }}>AI Usage Log</h2>
            <a href="/api/v1/ai/usage-logs?format=csv"><Button size="sm" variant="secondary">Export CSV</Button></a>
          </div>
          {logs.length === 0 ? <EmptyState title="No AI logs yet" description="AI tool usage records will appear here." /> : (
            <table className="fb-table">
              <thead><tr><th>Tool</th><th>Task</th><th>Where Used</th><th>Decision</th><th>Tests</th></tr></thead>
              <tbody>
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td><strong>{l.tool_name}</strong></td>
                    <td>{l.task_performed}</td>
                    <td>{l.where_used}</td>
                    <td>{l.decision_reason}</td>
                    <td><Badge status={l.test_results || "Passed"} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
      <Toast message={toast} />
    </main>
  );
}
