import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, LogOut } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";
import { Button, Modal } from "./ui";

interface NotificationItem {
  id: number;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export function Navbar() {
  const { user, logout } = useAuth();
  const qc = useQueryClient();
  const [notifOpen, setNotifOpen] = useState(false);

  const { data: notes = [] } = useQuery({
    queryKey: ["notifications", user?.id],
    enabled: Boolean(user),
    queryFn: async () => {
      const res = await apiRequest<NotificationItem[]>("/api/v1/notifications");
      return res.ok && res.data ? res.data : [];
    },
  });

  const unread = notes.filter((n) => !n.is_read).length;

  const markAllRead = async () => {
    await apiRequest("/api/v1/notifications/read", { method: "POST" });
    qc.invalidateQueries({ queryKey: ["notifications", user?.id] });
  };

  return (
    <header className="fb-navbar">
      <div className="fb-container fb-navbar-inner">
        <Link to="/" style={{ fontWeight: 700, fontSize: 18, color: "var(--fb-text)", display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ width: 9, height: 9, borderRadius: "9999px", background: "var(--fb-primary)" }} />
          FoodBridge
        </Link>

        <nav aria-label="Primary" style={{ display: "flex", gap: 20, fontSize: 14, fontWeight: 500 }}>
          <Link to="/" style={{ color: "var(--fb-muted)" }}>Overview</Link>
          <Link to="/donations" style={{ color: "var(--fb-muted)" }}>Live Marketplace</Link>
          <a href="/#how-it-works" style={{ color: "var(--fb-muted)" }}>How It Works</a>
        </nav>

        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {user ? (
            <>
              <Button variant="secondary" size="sm" onClick={() => setNotifOpen(true)} aria-label="Notifications">
                <Bell size={15} />
                {unread > 0 && <span style={{ color: "var(--fb-primary)", fontWeight: 700 }}>{unread}</span>}
              </Button>
              <Link to={`/dashboard/${user.role}`}>
                <Button variant="secondary" size="sm">
                  {user.full_name} ({user.role.toUpperCase()})
                </Button>
              </Link>
              <Button variant="secondary" size="sm" onClick={logout} aria-label="Sign out">
                <LogOut size={15} />
              </Button>
            </>
          ) : (
            <>
              <Link to="/login"><Button variant="secondary" size="sm">Sign In</Button></Link>
              <Link to="/register"><Button variant="primary" size="sm">Partner With Us</Button></Link>
            </>
          )}
        </div>
      </div>

      <Modal open={notifOpen} title="Notifications" onClose={() => setNotifOpen(false)}>
        <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 8 }}>
          <Button variant="secondary" size="sm" onClick={markAllRead}>Mark all read</Button>
        </div>
        {notes.length === 0 ? (
          <p style={{ color: "var(--fb-muted)", fontSize: 14 }}>No notifications yet.</p>
        ) : (
          <div style={{ maxHeight: 320, overflowY: "auto" }}>
            {notes.map((n) => (
              <div key={n.id} style={{ padding: "8px 0", borderBottom: "1px solid var(--fb-border)" }}>
                <div style={{ fontWeight: 600, fontSize: 13 }}>{n.title}</div>
                <div style={{ fontSize: 13, color: "var(--fb-muted)" }}>{n.message}</div>
              </div>
            ))}
          </div>
        )}
      </Modal>
    </header>
  );
}
