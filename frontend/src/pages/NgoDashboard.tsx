import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { LeafletMap } from "../components/LeafletMap";
import { Badge, Button, EmptyState, Input, Skeleton, Tabs, Toast } from "../components/ui";

export function NgoDashboard() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState("discover");
  const [toast, setToast] = useState<string | null>(null);
  const [ragQ, setRagQ] = useState("");
  const [ragRes, setRagRes] = useState<{ answer: string; sources: any[] } | null>(null);

  const notify = (m: string) => {
    setToast(m);
    setTimeout(() => setToast(null), 3000);
  };

  const { data: donations = [], isLoading } = useQuery({
    queryKey: ["ngo-donations"],
    queryFn: async () => {
      const res = await apiRequest<any[]>("/api/v1/donations");
      return res.ok && res.data ? res.data : [];
    },
  });

  const { data: myReqs = [] } = useQuery({
    queryKey: ["ngo-requests", user?.id],
    enabled: Boolean(user),
    queryFn: async () => {
      const res = await apiRequest<any[]>("/api/v1/requests/my");
      return res.ok && res.data ? res.data : [];
    },
  });

  const { data: dists = [] } = useQuery({
    queryKey: ["ngo-distributions", user?.id],
    enabled: Boolean(user),
    queryFn: async () => {
      const res = await apiRequest<any[]>("/api/v1/distributions");
      return res.ok && res.data ? res.data : [];
    },
  });

  if (!user || (user.role !== "ngo" && user.role !== "admin")) {
    return (
      <main className="fb-container" style={{ padding: "32px 16px" }}>
        <EmptyState title="NGO access required" description="Please sign in with an NGO account." />
      </main>
    );
  }

  const requestBatch = async (id: number, qty: number) => {
    const res = await apiRequest(`/api/v1/donations/${id}/requests`, {
      method: "POST",
      body: JSON.stringify({ requested_quantity: qty, estimated_pickup_minutes: 30 }),
    });
    notify(res.ok ? "Request submitted!" : res.error?.message || "Failed.");
    qc.invalidateQueries({ queryKey: ["ngo-requests"] });
  };

  const askRag = async (e: FormEvent) => {
    e.preventDefault();
    const res = await apiRequest<{ answer: string; sources: any[] }>("/api/v1/ai/rag-query", {
      method: "POST",
      body: JSON.stringify({ question: ragQ }),
    });
    if (res.ok && res.data) setRagRes(res.data);
  };

  const avail = donations.filter((d) => ["Available", "Requested"].includes(d.status));
  const mapNodes = avail
    .filter((d) => d.latitude && d.longitude)
    .map((d) => ({
      id: `d-${d.id}`,
      type: "donor" as const,
      name: d.donor_name,
      detail: `${d.title} (${d.servings} servings)`,
      lat: d.latitude,
      lng: d.longitude,
    }));

  return (
    <main className="fb-container" style={{ padding: "28px 16px" }}>
      <h1 style={{ fontSize: 24, margin: "0 0 6px" }}>NGO Dashboard</h1>
      <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: "0 0 18px" }}>
        {user.organization?.organization_name} — <Badge status={user.organization?.verification_status || "pending"} />
      </p>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "discover", label: `Discover Food (${avail.length})` },
          { id: "requests", label: `My Requests (${myReqs.length})` },
          { id: "distributions", label: "Distributions" },
          { id: "safety", label: "Safety Guide (RAG)" },
        ]}
      />

      {tab === "discover" && (
        <div className="fb-grid-2">
          <div className="fb-card">
            {isLoading ? <Skeleton rows={3} /> : avail.length === 0 ? (
              <EmptyState title="No available donations" description="Check back soon for new surplus food listings." />
            ) : avail.map((d) => (
              <div key={d.id} style={{ padding: "10px 0", borderBottom: "1px solid var(--fb-border)" }}>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <strong style={{ fontSize: 14 }}>{d.title}</strong>
                  <Badge status={d.status} />
                </div>
                <div style={{ fontSize: 13, color: "var(--fb-muted)", margin: "4px 0 8px" }}>
                  {d.servings} servings • {d.city} • {d.hours_remaining}h left
                </div>
                <Button size="sm" onClick={() => requestBatch(d.id, d.quantity)}>Request Pickup</Button>
              </div>
            ))}
          </div>
          <div className="fb-card">
            <LeafletMap nodes={mapNodes} height={340} />
          </div>
        </div>
      )}

      {tab === "requests" && (
        <div className="fb-card fb-table-wrap">
          {myReqs.length === 0 ? <EmptyState title="No requests yet" description="Request food from the Discover tab." /> : (
            <table className="fb-table">
              <thead><tr><th>Donation</th><th>Qty</th><th>Request Status</th><th>Pickup Info</th></tr></thead>
              <tbody>
                {myReqs.map((r) => (
                  <tr key={r.id}>
                    <td>{r.donation_title}</td>
                    <td>{r.requested_quantity}</td>
                    <td><Badge status={r.status} /></td>
                    <td>{r.status === "Accepted" ? `Code: ${r.pickup_code} • ${r.pickup_address}` : "Hidden until accepted"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === "distributions" && (
        <div className="fb-card fb-table-wrap">
          {dists.length === 0 ? <EmptyState title="No distributions yet" description="Completed pickups will appear here." /> : (
            <table className="fb-table">
              <thead><tr><th>Donation</th><th>Beneficiaries Served</th><th>Location</th><th>Notes</th></tr></thead>
              <tbody>
                {dists.map((d) => (
                  <tr key={d.id}>
                    <td>{d.donation_title}</td>
                    <td>{d.beneficiaries_served}</td>
                    <td>{d.distribution_location}</td>
                    <td>{d.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === "safety" && (
        <div className="fb-card">
          <form onSubmit={askRag} style={{ display: "flex", gap: 8, marginBottom: 14 }}>
            <div style={{ flex: 1 }}><Input placeholder="Ask about food storage or shelf-life..." value={ragQ} onChange={(e) => setRagQ(e.target.value)} required /></div>
            <Button type="submit">Ask</Button>
          </form>
          {ragRes && (
            <div>
              <div style={{ whiteSpace: "pre-line", fontSize: 14, marginBottom: 10 }}>{ragRes.answer}</div>
              {ragRes.sources.map((s) => (
                <div key={s.chunk_id} style={{ padding: 8, borderLeft: "3px solid var(--fb-primary)", background: "var(--fb-bg)", marginBottom: 6, fontSize: 13 }}>
                  <strong>{s.title}</strong> (score: {s.score}) — {s.content}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      <Toast message={toast} />
    </main>
  );
}
