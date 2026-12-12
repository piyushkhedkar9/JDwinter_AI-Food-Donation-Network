import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "../lib/api";
import { getCurrentLocation } from "../lib/geolocation";
import { useAuth } from "../context/AuthContext";
import { Badge, Button, EmptyState, Input, Select, Skeleton, Toast } from "../components/ui";

interface DonationItem {
  id: number;
  title: string;
  description: string;
  donor_name: string;
  category: string;
  quantity: number;
  unit: string;
  servings: number;
  city: string;
  hours_remaining: number;
  distance_km: number | null;
  status: string;
}

export function MarketplacePage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [radiusKm, setRadiusKm] = useState("");
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const { data: donations = [], isLoading, isError } = useQuery({
    queryKey: ["marketplace", q, category, radiusKm, coords],
    queryFn: async () => {
      const params = new URLSearchParams();
      if (q) params.set("q", q);
      if (category) params.set("category", category);
      if (coords) {
        params.set("lat", String(coords.lat));
        params.set("lng", String(coords.lng));
        params.set("sort", "distance");
        if (radiusKm) params.set("radius_km", radiusKm);
      }
      const res = await apiRequest<DonationItem[]>(`/api/v1/donations?${params.toString()}`);
      return res.ok && res.data ? res.data : [];
    },
  });

  const useMyLocation = async () => {
    try {
      const location = await getCurrentLocation();
      setCoords({ lat: location.latitude, lng: location.longitude });
      setToast("Using your current location for distance filtering.");
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Unable to get your location.");
    }
    setTimeout(() => setToast(null), 3000);
  };

  const requestDonation = async (id: number, qty: number) => {
    const res = await apiRequest(`/api/v1/donations/${id}/requests`, {
      method: "POST",
      body: JSON.stringify({ requested_quantity: qty, estimated_pickup_minutes: 30 }),
    });
    setToast(res.ok ? "Pickup request submitted!" : res.error?.message || "Could not submit request.");
    setTimeout(() => setToast(null), 3000);
    qc.invalidateQueries({ queryKey: ["marketplace"] });
  };

  return (
    <main className="fb-container" style={{ padding: "32px 16px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: 24, margin: "0 0 4px" }}>Live Food Marketplace</h1>
          <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: 0 }}>Browse verified surplus meals with real-time distance filtering.</p>
        </div>
        <Button variant="secondary" size="sm" onClick={useMyLocation}>Use My Location</Button>
      </div>

      <div className="fb-card" style={{ marginBottom: 20, display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12 }}>
        <Input label="Search" placeholder="Food or city..." value={q} onChange={(e) => setQ(e.target.value)} />
        <Select label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All Categories</option>
          <option value="Cooked Meals">Cooked Meals</option>
          <option value="Bakery">Bakery</option>
          <option value="Fruits">Fruits</option>
          <option value="Vegetables">Vegetables</option>
          <option value="Dairy & Beverages">Dairy &amp; Beverages</option>
          <option value="Packaged Food">Packaged Food</option>
        </Select>
        <Input label="Radius (km)" type="number" placeholder="e.g. 10" value={radiusKm} onChange={(e) => setRadiusKm(e.target.value)} />
      </div>

      {isLoading ? (
        <Skeleton rows={4} />
      ) : isError ? (
        <EmptyState title="Unable to load donations" description="Please check your connection and try again." />
      ) : donations.length === 0 ? (
        <EmptyState title="No donations found" description="Try clearing your category or distance filters." />
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))", gap: 16 }}>
          {donations.map((d) => (
            <div key={d.id} className="fb-card" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start", gap: 8, marginBottom: 8 }}>
                  <h2 style={{ fontSize: 16, margin: 0 }}>{d.title}</h2>
                  <Badge status={d.status} />
                </div>
                <p style={{ fontSize: 13, color: "var(--fb-muted)", margin: "0 0 10px" }}>{d.description || "Surplus meal listing"}</p>
                <div style={{ fontSize: 13, display: "flex", flexDirection: "column", gap: 4 }}>
                  <div><strong>Donor:</strong> {d.donor_name}</div>
                  <div><strong>Quantity:</strong> {d.quantity} {d.unit} ({d.servings} servings)</div>
                  <div><strong>Location:</strong> {d.city} {d.distance_km !== null ? `• ${d.distance_km} km` : ""}</div>
                  <div><strong>Window:</strong> {d.hours_remaining}h left</div>
                </div>
              </div>
              {user?.role === "ngo" && (d.status === "Available" || d.status === "Requested") && (
                <Button size="sm" style={{ marginTop: 14 }} onClick={() => requestDonation(d.id, d.quantity)}>
                  Request Pickup
                </Button>
              )}
            </div>
          ))}
        </div>
      )}
      <Toast message={toast} />
    </main>
  );
}
