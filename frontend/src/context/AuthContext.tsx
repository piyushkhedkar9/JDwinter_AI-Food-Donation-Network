import React, { createContext, useContext, useEffect, useState } from "react";
import { apiRequest, getCookie, setAccessToken } from "../lib/api";

export interface UserSession {
  id: number;
  full_name: string;
  email?: string;
  phone?: string;
  role: "donor" | "ngo" | "volunteer" | "admin";
  email_verified: boolean;
  donor_profile?: { id: number; donor_type: string; business_name: string; address: string; city: string; verification_status: string };
  organization?: { id: number; organization_name: string; address: string; city: string; verification_status: string };
  ngo_profile?: { id: number; food_needs: string; capacity_servings: number };
  volunteer_profile?: { id: number; vehicle_type: string; service_area: string; availability_status: string };
}

interface AuthCtx {
  user: UserSession | null;
  loading: boolean;
  refreshUser: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthCtx>({
  user: null,
  loading: true,
  refreshUser: async () => {},
  logout: async () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserSession | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = async () => {
    setLoading(true);
    const res = await apiRequest<UserSession>("/api/v1/auth/me");
    setUser(res.ok ? res.data : null);
    setLoading(false);
  };

  const logout = async () => {
    const csrf = getCookie("fb_csrf");
    await apiRequest("/api/v1/auth/logout", {
      method: "POST",
      headers: csrf ? { "X-CSRF-Token": csrf } : {},
    });
    setAccessToken(null);
    setUser(null);
  };

  useEffect(() => {
    refreshUser();
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, refreshUser, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
