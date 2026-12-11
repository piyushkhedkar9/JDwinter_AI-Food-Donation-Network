import React from "react";

export function Button({
  variant = "primary",
  size = "md",
  children,
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger";
  size?: "md" | "sm";
}) {
  const v = variant === "primary" ? "fb-btn-primary" : variant === "danger" ? "fb-btn-danger" : "fb-btn-secondary";
  const s = size === "sm" ? "fb-btn-sm" : "";
  return (
    <button className={`fb-btn ${v} ${s} ${className}`} {...props}>
      {children}
    </button>
  );
}

export function Input({
  label,
  id,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { label?: string }) {
  return (
    <div className="fb-field">
      {label && <label className="fb-label" htmlFor={id}>{label}</label>}
      <input id={id} className="fb-input" {...props} />
    </div>
  );
}

export function Select({
  label,
  id,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) {
  return (
    <div className="fb-field">
      {label && <label className="fb-label" htmlFor={id}>{label}</label>}
      <select id={id} className="fb-select" {...props}>
        {children}
      </select>
    </div>
  );
}

export function Badge({ status }: { status: string }) {
  const s = (status || "").toLowerCase();
  const tone =
    s.includes("available") || s.includes("verified") || s.includes("completed") || s.includes("delivered") || s.includes("passed")
      ? "fb-badge-success"
      : s.includes("pending") || s.includes("requested") || s.includes("assigned")
      ? "fb-badge-warn"
      : s.includes("accepted") || s.includes("collected")
      ? "fb-badge-info"
      : s.includes("rejected") || s.includes("expired") || s.includes("cancelled") || s.includes("open")
      ? "fb-badge-danger"
      : "fb-badge-neutral";
  return <span className={`fb-badge ${tone}`}>{status}</span>;
}

export function Tabs({
  tabs,
  active,
  onChange,
}: {
  tabs: { id: string; label: string }[];
  active: string;
  onChange: (id: string) => void;
}) {
  return (
    <div role="tablist" style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 16 }}>
      {tabs.map((t) => (
        <Button
          key={t.id}
          role="tab"
          aria-selected={active === t.id}
          variant={active === t.id ? "primary" : "secondary"}
          size="sm"
          onClick={() => onChange(t.id)}
        >
          {t.label}
        </Button>
      ))}
    </div>
  );
}

export function Skeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="fb-skeleton" />
      ))}
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div style={{ textAlign: "center", padding: "32px 16px", color: "var(--fb-muted)" }}>
      <div style={{ fontWeight: 600, color: "var(--fb-text)", marginBottom: 4 }}>{title}</div>
      <div style={{ fontSize: 14 }}>{description}</div>
    </div>
  );
}

export function Modal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div
      role="dialog"
      aria-modal="true"
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(15, 23, 42, 0.45)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 80,
        padding: 16,
      }}
    >
      <div className="fb-card" style={{ width: "100%", maxWidth: 480 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <h3 style={{ margin: 0, fontSize: 16 }}>{title}</h3>
          <Button variant="secondary" size="sm" onClick={onClose}>Close</Button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Toast({ message }: { message: string | null }) {
  if (!message) return null;
  return <div className="fb-toast" role="status">{message}</div>;
}
