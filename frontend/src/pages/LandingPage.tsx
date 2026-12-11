import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Route, ShieldCheck, Zap } from "lucide-react";
import { apiRequest } from "../lib/api";
import { LeafletMap, MapNode } from "../components/LeafletMap";
import { Badge, Button } from "../components/ui";

interface DonationSummary {
  id: number;
  donor_name: string;
  title: string;
  servings: number;
  city: string;
  status: string;
  latitude: number | null;
  longitude: number | null;
}

interface NgoSummary {
  id: number;
  organization_name: string;
  city: string;
  capacity_servings?: number;
  verification_status: string;
  latitude: number | null;
  longitude: number | null;
}

const FALLBACK_DISPATCH = [
  { id: 1, donor_name: "Haldiram's Kitchen", detail: "45 Veg Meals • Pickup in 18 mins", status: "Safety Verified" },
  { id: 2, donor_name: "Tuli Imperial", detail: "30 Meal Boxes • Assigned to Asha Community Kitchen", status: "Accepted" },
  { id: 3, donor_name: "GreenLeaf Catering", detail: "40 Veg Biryani Packets • Dharampeth, Nagpur", status: "Available" },
];

const FALLBACK_NODES: MapNode[] = [
  { id: "d1", type: "donor", name: "Haldiram's Kitchen", detail: "45 Veg Meals • Nagpur", lat: 21.1438, lng: 79.0642 },
  { id: "d2", type: "donor", name: "Tuli Imperial", detail: "30 Meal Boxes • Civil Lines", lat: 21.153, lng: 79.0735 },
  { id: "n1", type: "ngo", name: "Asha Community Kitchen", detail: "Verified NGO • 80 servings", lat: 21.1458, lng: 79.0882 },
  { id: "n2", type: "ngo", name: "Seva Shelter Home", detail: "Verified NGO • 50 servings", lat: 21.1539, lng: 79.0715 },
];

export function LandingPage() {
  const [filter, setFilter] = useState<"all" | "donor" | "ngo">("all");

  const { data: donations = [] } = useQuery({
    queryKey: ["landing-donations"],
    queryFn: async () => {
      const res = await apiRequest<DonationSummary[]>("/api/v1/donations");
      return res.ok && res.data ? res.data : [];
    },
  });

  const { data: ngos = [] } = useQuery({
    queryKey: ["landing-ngos"],
    queryFn: async () => {
      const res = await apiRequest<NgoSummary[]>("/api/v1/ngos");
      return res.ok && res.data ? res.data : [];
    },
  });

  const dispatchRows =
    donations.length > 0
      ? donations.slice(0, 3).map((d) => ({
          id: d.id,
          donor_name: d.donor_name,
          detail: `${d.servings} servings • ${d.title} • ${d.city}`,
          status: d.status,
        }))
      : FALLBACK_DISPATCH;

  const liveNodes: MapNode[] = [
    ...donations
      .filter((d) => d.latitude && d.longitude)
      .map((d) => ({
        id: `d-${d.id}`,
        type: "donor" as const,
        name: d.donor_name,
        detail: `${d.title} (${d.servings} servings)`,
        lat: d.latitude!,
        lng: d.longitude!,
      })),
    ...ngos
      .filter((n) => n.latitude && n.longitude && n.verification_status === "verified")
      .map((n) => ({
        id: `n-${n.id}`,
        type: "ngo" as const,
        name: n.organization_name,
        detail: `Verified NGO • ${n.capacity_servings || 50} servings`,
        lat: n.latitude!,
        lng: n.longitude!,
      })),
  ];

  const nodes = (liveNodes.length > 0 ? liveNodes : FALLBACK_NODES).filter(
    (n) => filter === "all" || n.type === filter
  );

  return (
    <main>
      <section style={{ background: "#ffffff", borderBottom: "1px solid var(--fb-border)", padding: "64px 0" }}>
        <div className="fb-container fb-grid-2" style={{ alignItems: "center", gap: 36 }}>
          <div>
            <span className="fb-badge fb-badge-neutral" style={{ marginBottom: 14 }}>
              Live Surplus Food Network • Nagpur
            </span>
            <h1 style={{ fontSize: "clamp(30px, 4vw, 44px)", lineHeight: 1.15, letterSpacing: "-0.025em", margin: "0 0 14px" }}>
              Coordinated Surplus Food Rescue for Restaurants, NGOs &amp; Volunteers
            </h1>
            <p style={{ color: "var(--fb-muted)", fontSize: 16, marginBottom: 24 }}>
              Connect surplus restaurant meals with verified local NGOs and volunteer drivers in minutes—reducing food waste with real-time dispatch and automated safety verification.
            </p>
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
              <Link to="/donations"><Button variant="primary">Explore Live Donations</Button></Link>
              <Link to="/register"><Button variant="secondary">Partner With Us</Button></Link>
            </div>
          </div>

          <div className="fb-card" style={{ padding: 0, overflow: "hidden" }}>
            <div style={{ padding: "12px 16px", background: "var(--fb-bg)", borderBottom: "1px solid var(--fb-border)", fontWeight: 600, fontSize: 13 }}>
              Live Rescue Dispatch — Nagpur Operations
            </div>
            {dispatchRows.map((r) => (
              <div key={r.id} style={{ padding: "14px 16px", borderBottom: "1px solid var(--fb-border)", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <div>
                  <div style={{ fontWeight: 600, fontSize: 14 }}>{r.donor_name}</div>
                  <div style={{ fontSize: 13, color: "var(--fb-muted)" }}>{r.detail}</div>
                </div>
                <Badge status={r.status} />
              </div>
            ))}
          </div>
        </div>
      </section>

      <section style={{ padding: "56px 0", borderBottom: "1px solid var(--fb-border)" }}>
        <div className="fb-container" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16 }}>
          <div className="fb-card">
            <Zap size={20} />
            <h2 style={{ fontSize: 16, margin: "10px 0 6px" }}>15-Minute Rapid Dispatch</h2>
            <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: 0 }}>Automated alerts match surplus food with the nearest verified volunteer driver.</p>
          </div>
          <div className="fb-card">
            <ShieldCheck size={20} />
            <h2 style={{ fontSize: 16, margin: "10px 0 6px" }}>Food Safety &amp; Shelf-Life Verified</h2>
            <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: 0 }}>Built-in packaging, temperature window, and hygiene verification before pickup.</p>
          </div>
          <div className="fb-card">
            <Route size={20} />
            <h2 style={{ fontSize: 16, margin: "10px 0 6px" }}>End-to-End Chain of Custody</h2>
            <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: 0 }}>Real-time status tracking from restaurant kitchen to NGO distribution.</p>
          </div>
        </div>
      </section>

      <section style={{ background: "#ffffff", padding: "56px 0", borderBottom: "1px solid var(--fb-border)" }}>
        <div className="fb-container">
          <h2 style={{ fontSize: 24, letterSpacing: "-0.02em", margin: "0 0 6px" }}>Live Rescue Network</h2>
          <p style={{ color: "var(--fb-muted)", fontSize: 14, margin: "0 0 20px" }}>
            Real-time geospatial view of active donor kitchens, verified NGO hubs, and active routes in Nagpur
          </p>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 14 }}>
            <div style={{ display: "flex", gap: 8 }}>
              <Button size="sm" variant={filter === "all" ? "primary" : "secondary"} onClick={() => setFilter("all")}>All Nodes</Button>
              <Button size="sm" variant={filter === "donor" ? "primary" : "secondary"} onClick={() => setFilter("donor")}>Active Donors</Button>
              <Button size="sm" variant={filter === "ngo" ? "primary" : "secondary"} onClick={() => setFilter("ngo")}>Verified NGOs</Button>
            </div>
            <span style={{ fontSize: 13, fontWeight: 600, color: "var(--fb-muted)" }}>{nodes.length} Active Nodes</span>
          </div>
          <div className="fb-grid-2">
            <div className="fb-card" style={{ maxHeight: 400, overflowY: "auto" }}>
              {nodes.map((n) => (
                <div key={n.id} style={{ padding: "10px 0", borderBottom: "1px solid var(--fb-border)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ fontSize: 14 }}>{n.name}</strong>
                    <Badge status={n.type === "donor" ? "Available" : "Verified"} />
                  </div>
                  <div style={{ fontSize: 13, color: "var(--fb-muted)" }}>{n.detail}</div>
                </div>
              ))}
            </div>
            <LeafletMap nodes={nodes} height={400} />
          </div>
        </div>
      </section>

      <section id="how-it-works" style={{ padding: "56px 0", borderBottom: "1px solid var(--fb-border)" }}>
        <div className="fb-container">
          <h2 style={{ fontSize: 24, letterSpacing: "-0.02em", margin: "0 0 20px" }}>How It Works</h2>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16 }}>
            <div className="fb-card">
              <Badge status="01" />
              <h3 style={{ fontSize: 16, margin: "10px 0 6px" }}>List Surplus Meals</h3>
              <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: 0 }}>Restaurants and caterers log quantity, packaging, and pickup deadline.</p>
            </div>
            <div className="fb-card">
              <Badge status="02" />
              <h3 style={{ fontSize: 16, margin: "10px 0 6px" }}>Automated NGO &amp; Driver Match</h3>
              <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: 0 }}>Verified NGOs are ranked by distance, urgency, and capacity while drivers are notified.</p>
            </div>
            <div className="fb-card">
              <Badge status="03" />
              <h3 style={{ fontSize: 16, margin: "10px 0 6px" }}>Verified Handover</h3>
              <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: 0 }}>A 6-character pickup code confirms handover and logs final community distribution.</p>
            </div>
          </div>
        </div>
      </section>

      <footer style={{ background: "#ffffff", padding: "20px 0", fontSize: 13, color: "var(--fb-muted)" }}>
        <div className="fb-container" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
          <span><strong>FoodBridge</strong> &copy; 2026</span>
          <div style={{ display: "flex", gap: 16 }}>
            <Link to="/">Overview</Link>
            <Link to="/donations">Live Marketplace</Link>
            <Link to="/login">Sign In</Link>
          </div>
        </div>
      </footer>
    </main>
  );
}
