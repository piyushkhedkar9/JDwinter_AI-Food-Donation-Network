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
  const onSelectLocationRef = useRef(onSelectLocation);
  const [tileError, setTileError] = useState(false);
  onSelectLocationRef.current = onSelectLocation;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    setTileError(false);
    const map = L.map(containerRef.current).setView([21.1458, 79.0882], 12);
    const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    });
    tiles.on("tileerror", () => setTileError(true));
    tiles.addTo(map);
    layerRef.current = L.layerGroup().addTo(map);

    map.on("click", (e: L.LeafletMouseEvent) => {
      onSelectLocationRef.current?.(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    });

    mapRef.current = map;
    const invalidateSize = () => map.invalidateSize({ pan: false });
    const resizeObserver =
      typeof ResizeObserver === "undefined" ? null : new ResizeObserver(invalidateSize);
    resizeObserver?.observe(containerRef.current);
    window.addEventListener("resize", invalidateSize);
    const frame = window.requestAnimationFrame(invalidateSize);

    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("resize", invalidateSize);
      resizeObserver?.disconnect();
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, []);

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
    window.requestAnimationFrame(() => map.invalidateSize({ pan: false }));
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
          Map tiles are unavailable. Locations and coordinates remain available below.
        </div>
      )}
      {tileError && nodes.length > 0 && (
        <ul
          aria-label="Map location fallback"
          style={{
            margin: "8px 0 0",
            padding: "8px 12px 8px 28px",
            border: "1px solid var(--fb-border)",
            borderRadius: 8,
            background: "#fff",
            fontSize: 12,
          }}
        >
          {nodes.map((node) => (
            <li key={node.id} style={{ marginBottom: 4 }}>
              <button
                type="button"
                onClick={() => {
                  mapRef.current?.setView([node.lat, node.lng], 14);
                  onSelectLocationRef.current?.(node.lat, node.lng);
                }}
                style={{ padding: 0, border: 0, background: "none", color: "var(--fb-primary)", cursor: "pointer" }}
              >
                {node.name}
              </button>
              {" — "}
              {node.detail} ({node.lat.toFixed(4)}, {node.lng.toFixed(4)})
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
