import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Badge, Button, EmptyState, Skeleton, Toast } from "../components/ui";

export function VolunteerDashboard() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [toast, setToast] = useState<string | null>(null);

  const notify = (m: string) => {
    setToast(m);
    setTimeout(() => setToast(null), 3000);
  };

  const { data: pickups = [], isLoading } = useQuery({
    queryKey: ["vol-pickups", user?.id],
    enabled: Boolean(user),
    queryFn: async () => {
      const res = await apiRequest<any[]>("/api/v1/pickups");
      return res.ok && res.data ? res.data : [];
    },
  });

  if (!user || (user.role !== "volunteer" && user.role !== "admin")) {
    return (
      <main className="fb-container" style={{ padding: "32px 16px" }}>
        <EmptyState title="Volunteer access required" description="Please sign in with a Volunteer account." />
      </main>
    );
  }

  const claim = async (id: number) => {
    const res = await apiRequest(`/api/v1/pickups/${id}/claim`, { method: "POST" });
    notify(res.ok ? "Pickup claimed!" : res.error?.message || "Failed.");
    qc.invalidateQueries({ queryKey: ["vol-pickups"] });
  };

  const advance = async (donationId: number, status: string, pickupCode = "") => {
    const res = await apiRequest(`/api/v1/donations/${donationId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, pickup_code: pickupCode }),
    });
    notify(res.ok ? `Status updated to ${status}` : res.error?.message || "Failed.");
    qc.invalidateQueries({ queryKey: ["vol-pickups"] });
  };

  return (
    <main className="fb-container" style={{ padding: "28px 16px" }}>
      <h1 style={{ fontSize: 24, margin: "0 0 6px" }}>Volunteer Dispatch Dashboard</h1>
      <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: "0 0 18px" }}>
        Availability: <Badge status={user.volunteer_profile?.availability_status || "Available"} />
      </p>

      <div className="fb-card fb-table-wrap">
        {isLoading ? <Skeleton rows={3} /> : pickups.length === 0 ? (
          <EmptyState title="No pickup tasks yet" description="Accepted donations appear here for dispatch." />
        ) : (
          <table className="fb-table">
            <thead><tr><th>Donation</th><th>Pickup</th><th>Drop-off NGO</th><th>Code</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>
              {pickups.map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.donation_title}</strong></td>
                  <td style={{ fontSize: 13 }}>{p.pickup_address}</td>
                  <td style={{ fontSize: 13 }}>{p.ngo_name} ({p.ngo_address})</td>
                  <td><strong>{p.pickup_code}</strong></td>
                  <td><Badge status={p.status} /></td>
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {!p.volunteer_id && <Button size="sm" variant="secondary" onClick={() => claim(p.id)}>Claim</Button>}
                      {(p.status === "Assigned" || p.status === "On the Way") && (
                        <Button size="sm" onClick={() => advance(p.donation_id, "Collected", p.pickup_code)}>Verify Pickup</Button>
                      )}
                      {p.status === "Collected" && (
                        <Button size="sm" onClick={() => advance(p.donation_id, "Completed")}>Confirm Delivery</Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <Toast message={toast} />
    </main>
  );
}
