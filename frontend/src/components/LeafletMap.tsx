import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

export interface MapNode {
  id: string;
  type: "donor" | "ngo";
  name: string;
  detail: string;
  lat: number;
  lng: number;
}

export function LeafletMap({
  nodes,
  height = 400,
  onSelectLocation,
}: {
  nodes: MapNode[];
  height?: number;
  onSelectLocation?: (lat: number, lng: number) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);
  const [tileError, setTileError] = useState(false);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current).setView([21.1458, 79.0882], 12);
    const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    });
    tiles.on("tileerror", () => setTileError(true));
    tiles.addTo(map);
    layerRef.current = L.layerGroup().addTo(map);

    if (onSelectLocation) {
      map.on("click", (e: L.LeafletMouseEvent) => {
        onSelectLocation(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
      });
    }

    mapRef.current = map;
    setTimeout(() => map.invalidateSize(), 150);

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [onSelectLocation]);

  useEffect(() => {
    const map = mapRef.current;
    const layer = layerRef.current;
    if (!map || !layer) return;

    layer.clearLayers();
    const bounds: [number, number][] = [];
    nodes.forEach((n) => {
      const bg = n.type === "donor" ? "#059669" : "#1e293b";
      const icon = L.divIcon({
        className: "",
        html: `<div style="width:14px;height:14px;border-radius:9999px;background:${bg};border:2px solid #fff;box-shadow:0 0 0 3px rgba(15,23,42,0.18);"></div>`,
        iconSize: [14, 14],
        iconAnchor: [7, 7],
      });
      const marker = L.marker([n.lat, n.lng], { icon });
      const popupEl = document.createElement("div");
      const titleEl = document.createElement("strong");
      titleEl.textContent = n.name;
      const br = document.createElement("br");
      const subEl = document.createElement("span");
      subEl.textContent = n.detail;
      popupEl.append(titleEl, br, subEl);
      marker.bindPopup(popupEl);
      marker.addTo(layer);
      bounds.push([n.lat, n.lng]);
    });

    if (bounds.length > 1) {
      map.fitBounds(bounds, { padding: [30, 30], maxZoom: 14 });
    } else if (bounds.length === 1) {
      map.setView(bounds[0], 13);
    }
    setTimeout(() => map.invalidateSize(), 100);
  }, [nodes]);

  return (
    <div style={{ position: "relative" }}>
      <div
        ref={containerRef}
        style={{
          width: "100%",
          height,
          borderRadius: 10,
          border: "1px solid var(--fb-border)",
          background: "#f1f5f9",
        }}
      />
      {tileError && (
        <div
          style={{
            position: "absolute",
            bottom: 10,
            left: 10,
            background: "#fff",
            border: "1px solid var(--fb-border)",
            padding: "4px 10px",
            borderRadius: 6,
            fontSize: 12,
            color: "var(--fb-muted)",
            zIndex: 500,
          }}
        >
          Map tiles offline — coordinate pins remain active.
        </div>
      )}
    </div>
  );
}
