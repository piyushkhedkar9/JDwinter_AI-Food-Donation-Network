import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "../lib/api";
import { getCurrentLocation } from "../lib/geolocation";
import { useAuth } from "../context/AuthContext";
import { LeafletMap } from "../components/LeafletMap";
import { Badge, Button, EmptyState, Input, Select, Skeleton, Tabs, Toast } from "../components/ui";

export function DonorDashboard() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState("overview");
  const [toast, setToast] = useState<string | null>(null);

  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [category, setCategory] = useState("Cooked Meals");
  const [qty, setQty] = useState(30);
  const [expiryHours, setExpiryHours] = useState(4);
  const [address, setAddress] = useState("");
  const [lat, setLat] = useState(21.1425);
  const [lng, setLng] = useState(79.0607);

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3000);
  };

  const { data: donations = [], isLoading } = useQuery({
    queryKey: ["donor-donations", user?.id],
    enabled: Boolean(user),
    queryFn: async () => {
      const res = await apiRequest<any[]>("/api/v1/donations?mine=1");
      return res.ok && res.data ? res.data : [];
    },
  });

  const { data: requests = [] } = useQuery({
    queryKey: ["donor-requests", user?.id],
    enabled: Boolean(user),
    queryFn: async () => {
      const res = await apiRequest<any[]>("/api/v1/requests/my");
      return res.ok && res.data ? res.data : [];
    },
  });

  if (!user || (user.role !== "donor" && user.role !== "admin")) {
    return (
      <main className="fb-container" style={{ padding: "32px 16px" }}>
        <EmptyState title="Donor access required" description="Please sign in with a verified Donor account." />
      </main>
    );
  }

  const aiSuggest = async () => {
    if (!title.trim()) return notify("Enter a food title first.");
    const res = await apiRequest<any>("/api/v1/ai/suggest-category", {
      method: "POST",
      body: JSON.stringify({ title, description: desc }),
    });
    if (res.ok && res.data) {
      setCategory(res.data.suggested_category);
      setExpiryHours(res.data.recommended_expiry_hours);
      if (!desc) setDesc(res.data.suggested_description);
      notify(`AI suggested ${res.data.suggested_category} (${res.data.recommended_expiry_hours}h window).`);
    }
  };

  const createDonation = async (e: FormEvent) => {
    e.preventDefault();
    const res = await apiRequest("/api/v1/donations", {
      method: "POST",
      body: JSON.stringify({
        title,
        description: desc,
        category,
        quantity: Number(qty),
        servings: Number(qty),
        expiry_hours: Number(expiryHours),
        address,
        city: "Nagpur",
        latitude: lat,
        longitude: lng,
        donor_safety_confirmed: true,
      }),
    });
    if (res.ok) {
      setTitle("");
      setDesc("");
      qc.invalidateQueries({ queryKey: ["donor-donations"] });
      notify("Donation published!");
      setTab("donations");
    } else {
      notify(res.error?.message || "Failed to publish donation.");
    }
  };

  const decideReq = async (id: number, action: "accept" | "reject") => {
    const res = await apiRequest(`/api/v1/requests/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ action }),
    });
    notify(res.ok ? `Request ${action}ed.` : res.error?.message || "Action failed.");
    qc.invalidateQueries({ queryKey: ["donor-requests"] });
    qc.invalidateQueries({ queryKey: ["donor-donations"] });
  };

  const useMyLocation = async () => {
    try {
      const location = await getCurrentLocation();
      setLat(location.latitude);
      setLng(location.longitude);
      notify("Pickup coordinates updated from your location.");
    } catch (error) {
      notify(error instanceof Error ? error.message : "Unable to get your location.");
    }
  };

  const activeCount = donations.filter((d) => ["Available", "Requested", "Accepted"].includes(d.status)).length;
  const totalServings = donations.reduce((a, d) => a + (d.servings || 0), 0);

  return (
    <main className="fb-container" style={{ padding: "28px 16px" }}>
      <h1 style={{ fontSize: 24, margin: "0 0 6px" }}>Donor Dashboard</h1>
      <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: "0 0 18px" }}>
        Verification status: <Badge status={user.donor_profile?.verification_status || "pending"} />
      </p>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "overview", label: "Overview" },
          { id: "create", label: "Create Donation" },
          { id: "donations", label: "My Donations" },
          { id: "requests", label: `NGO Requests (${requests.filter((r) => r.status === "Pending").length})` },
        ]}
      />

      {tab === "overview" && (
        <div className="fb-grid-4">
          <div className="fb-card"><div style={{ fontSize: 12, color: "var(--fb-muted)" }}>TOTAL LISTINGS</div><div style={{ fontSize: 28, fontWeight: 700 }}>{donations.length}</div></div>
          <div className="fb-card"><div style={{ fontSize: 12, color: "var(--fb-muted)" }}>ACTIVE</div><div style={{ fontSize: 28, fontWeight: 700 }}>{activeCount}</div></div>
          <div className="fb-card"><div style={{ fontSize: 12, color: "var(--fb-muted)" }}>PENDING REQUESTS</div><div style={{ fontSize: 28, fontWeight: 700 }}>{requests.filter((r) => r.status === "Pending").length}</div></div>
          <div className="fb-card"><div style={{ fontSize: 12, color: "var(--fb-muted)" }}>SERVINGS LISTED</div><div style={{ fontSize: 28, fontWeight: 700 }}>{totalServings}</div></div>
        </div>
      )}

      {tab === "create" && (
        <div className="fb-grid-2">
          <form className="fb-card" onSubmit={createDonation}>
            <div style={{ display: "flex", gap: 8, alignItems: "end" }}>
              <div style={{ flex: 1 }}>
                <Input label="Food Title" required value={title} onChange={(e) => setTitle(e.target.value)} />
              </div>
              <Button type="button" variant="secondary" style={{ marginBottom: 12 }} onClick={aiSuggest}>AI Suggest</Button>
            </div>
            <Input label="Description" value={desc} onChange={(e) => setDesc(e.target.value)} />
            <Select label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="Cooked Meals">Cooked Meals</option>
              <option value="Bakery">Bakery</option>
              <option value="Fruits">Fruits</option>
              <option value="Vegetables">Vegetables</option>
              <option value="Dairy & Beverages">Dairy &amp; Beverages</option>
              <option value="Packaged Food">Packaged Food</option>
            </Select>
            <Input label="Quantity / Servings" type="number" min={1} value={qty} onChange={(e) => setQty(Number(e.target.value))} required />
            <Input label="Expiry Window (hours)" type="number" min={1} max={168} value={expiryHours} onChange={(e) => setExpiryHours(Number(e.target.value))} required />
            <Input label="Pickup Address" required value={address} onChange={(e) => setAddress(e.target.value)} />
            <Button type="submit" style={{ width: "100%" }}>Publish Donation</Button>
          </form>
          <div className="fb-card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <strong style={{ fontSize: 14 }}>Click map to pin pickup coordinates</strong>
              <Button size="sm" variant="secondary" onClick={useMyLocation}>
                Use my location
              </Button>
            </div>
            <LeafletMap
              height={320}
              nodes={[{ id: "pin", type: "donor", name: title || "Pickup Pin", detail: address || "Nagpur", lat, lng }]}
              onSelectLocation={(newLat, newLng) => { setLat(newLat); setLng(newLng); }}
            />
          </div>
        </div>
      )}

      {tab === "donations" && (
        <div className="fb-card fb-table-wrap">
          {isLoading ? <Skeleton rows={3} /> : donations.length === 0 ? (
            <EmptyState title="No donations yet" description="Create your first surplus food listing." />
          ) : (
            <table className="fb-table">
              <thead><tr><th>Title</th><th>Category</th><th>Servings</th><th>Status</th><th>Pickup Code</th></tr></thead>
              <tbody>
                {donations.map((d) => (
                  <tr key={d.id}>
                    <td><strong>{d.title}</strong></td>
                    <td>{d.category}</td>
                    <td>{d.servings}</td>
                    <td><Badge status={d.status} /></td>
                    <td>{d.pickup_code || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === "requests" && (
        <div className="fb-card fb-table-wrap">
          {requests.length === 0 ? (
            <EmptyState title="No requests yet" description="NGO pickup requests will appear here." />
          ) : (
            <table className="fb-table">
              <thead><tr><th>Donation</th><th>NGO</th><th>Qty</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {requests.map((r) => (
                  <tr key={r.id}>
                    <td>{r.donation_title}</td>
                    <td>{r.receiver_name}</td>
                    <td>{r.requested_quantity}</td>
                    <td><Badge status={r.status} /></td>
                    <td>
                      {r.status === "Pending" ? (
                        <div style={{ display: "flex", gap: 6 }}>
                          <Button size="sm" onClick={() => decideReq(r.id, "accept")}>Accept</Button>
                          <Button size="sm" variant="danger" onClick={() => decideReq(r.id, "reject")}>Reject</Button>
                        </div>
                      ) : r.pickup_code || "-"}
                    </td>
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
