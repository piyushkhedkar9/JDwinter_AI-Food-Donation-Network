import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { apiRequest, setAccessToken } from "../lib/api";
import { authErrorMessage } from "../lib/authErrors";
import { useAuth } from "../context/AuthContext";
import { Button, Input, Select } from "../components/ui";

type LoginUser = { token: string; user: { role: string } };

async function completeLogin(
  email: string,
  password: string
): Promise<{ ok: true; role: string } | { ok: false; code?: string; message: string }> {
  const res = await apiRequest<LoginUser>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  if (res.ok && res.data?.token && res.data.user) {
    setAccessToken(res.data.token);
    return { ok: true, role: res.data.user.role };
  }
  return {
    ok: false,
    code: res.error?.code,
    message: authErrorMessage(res.error?.code, res.error?.message || "Login failed."),
  };
}

export function LoginPage() {
  const navigate = useNavigate();
  const { refreshUser } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [resendMsg, setResendMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const finish = async (result: Awaited<ReturnType<typeof completeLogin>>) => {
    if (result.ok) {
      await refreshUser();
      navigate(`/dashboard/${result.role}`);
      return;
    }
    setErrorCode(result.code || null);
    setMsg(result.message);
  };

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setResendMsg(null);
    setErrorCode(null);
    setBusy(true);
    try {
      await finish(await completeLogin(email, password));
    } catch {
      setMsg("Unable to reach the server. Is the API running?");
    } finally {
      setBusy(false);
    }
  };

  const demoSignIn = async (demoEmail: string, demoPassword: string) => {
    setEmail(demoEmail);
    setPassword(demoPassword);
    setMsg(null);
    setErrorCode(null);
    setBusy(true);
    try {
      const result = await completeLogin(demoEmail, demoPassword);
      if (!result.ok && (result.code === "INVALID_CREDENTIALS" || result.code === "EMAIL_UNVERIFIED")) {
        setMsg("Demo sign-in is unavailable. Run `flask --app run seed-demo` to restore the verified demo accounts.");
        return;
      }
      await finish(result);
    } catch {
      setMsg("Unable to reach the server. Start the backend and seed demo data with `flask --app run seed-demo` if accounts are missing.");
    } finally {
      setBusy(false);
    }
  };

  const resendVerification = async () => {
    if (!email) {
      setResendMsg("Enter your email address first.");
      return;
    }
    const res = await apiRequest("/api/v1/auth/resend-verification", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
    setResendMsg(res.ok ? "If that account needs verification, a new email was sent." : authErrorMessage(res.error?.code, res.error?.message));
  };

  return (
    <div className="fb-container" style={{ maxWidth: 440, padding: "48px 16px" }}>
      <div className="fb-card">
        <h1 style={{ fontSize: 22, margin: "0 0 6px" }}>Sign In</h1>
        <p style={{ fontSize: 14, color: "var(--fb-muted)", margin: "0 0 18px" }}>Access your FoodBridge portal.</p>
        {msg && <div style={{ background: "var(--fb-danger-soft)", color: "var(--fb-danger)", padding: 10, borderRadius: 8, fontSize: 13, marginBottom: 12 }}>{msg}</div>}
        {resendMsg && <div style={{ background: "var(--fb-info-soft)", color: "var(--fb-info)", padding: 10, borderRadius: 8, fontSize: 13, marginBottom: 12 }}>{resendMsg}</div>}
        <form onSubmit={onSubmit}>
          <Input label="Email" id="login-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
          <Input label="Password" id="login-pw" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          <Button type="submit" disabled={busy} style={{ width: "100%" }}>{busy ? "Signing in..." : "Sign In"}</Button>
        </form>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13, marginTop: 14 }}>
          <Link to="/forgot-password">Forgot password?</Link>
          <button type="button" onClick={resendVerification} style={{ background: "none", border: "none", color: "var(--fb-primary)", cursor: "pointer", padding: 0, fontSize: 13 }}>
            Resend verification
          </button>
        </div>
        {errorCode === "EMAIL_UNVERIFIED" && (
          <p style={{ fontSize: 13, color: "var(--fb-muted)", marginTop: 10 }}>
            Your password is correct, but this account is not verified yet. Open the email link or use Resend verification.
          </p>
        )}
        <div style={{ marginTop: 18, fontSize: 12, fontWeight: 600, color: "var(--fb-muted)" }}>Demo accounts (after `flask seed-demo`)</div>
        <div style={{ display: "grid", gap: 8, marginTop: 8 }}>
          <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={() => demoSignIn("donor@foodbridge.demo", "DonorPass123")}>Donor demo</Button>
          <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={() => demoSignIn("ngo@foodbridge.demo", "NgoPass1234")}>NGO demo</Button>
          <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={() => demoSignIn("volunteer@foodbridge.demo", "VolPass1234")}>Volunteer demo</Button>
          <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={() => demoSignIn("admin@foodbridge.demo", "AdminPass123")}>Admin demo</Button>
        </div>
        <div style={{ textAlign: "center", fontSize: 13, marginTop: 12, color: "var(--fb-muted)" }}>
          New partner? <Link to="/register">Create account</Link>
        </div>
      </div>
    </div>
  );
}

export function RegisterPage() {
  const navigate = useNavigate();
  const [role, setRole] = useState("donor");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [address, setAddress] = useState("");
  const [city, setCity] = useState("Nagpur");
  const [businessName, setBusinessName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    const res = await apiRequest("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({
        full_name: fullName,
        email,
        phone,
        password,
        role,
        address,
        city,
        business_name: businessName,
        organization_name: orgName,
      }),
    });
    setBusy(false);
    if (res.ok) {
      setMsg({ text: "Registered. Check your email (Mailpit or console) to verify, then sign in.", ok: true });
      setTimeout(() => navigate("/verify-email"), 1200);
    } else {
      setMsg({ text: authErrorMessage(res.error?.code, res.error?.message || "Registration failed."), ok: false });
    }
  };

  return (
    <div className="fb-container" style={{ maxWidth: 520, padding: "48px 16px" }}>
      <div className="fb-card">
        <h1 style={{ fontSize: 22, margin: "0 0 6px" }}>Create Partner Account</h1>
        <p style={{ fontSize: 13, color: "var(--fb-muted)", margin: "0 0 16px" }}>
          Password must be at least 10 characters with a letter and digit. Email verification is required before sign-in.
        </p>
        {msg && (
          <div style={{ background: msg.ok ? "var(--fb-primary-soft)" : "var(--fb-danger-soft)", color: msg.ok ? "#047857" : "var(--fb-danger)", padding: 10, borderRadius: 8, fontSize: 13, marginBottom: 12 }}>
            {msg.text}
          </div>
        )}
        <form onSubmit={onSubmit}>
          <Select label="Role" id="reg-role" value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="donor">Donor (Restaurant / Hotel / Caterer / Individual)</option>
            <option value="ngo">NGO / Food Receiver</option>
            <option value="volunteer">Volunteer Driver</option>
          </Select>
          <Input label="Full Name" id="reg-name" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
          {role === "donor" && <Input label="Restaurant / Business Name" id="reg-biz" value={businessName} onChange={(e) => setBusinessName(e.target.value)} />}
          {role === "ngo" && <Input label="Organization Name" id="reg-org" value={orgName} onChange={(e) => setOrgName(e.target.value)} />}
          <Input label="Email" id="reg-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <Input label="Phone" id="reg-phone" required value={phone} onChange={(e) => setPhone(e.target.value)} />
          <Input label="Password" id="reg-pw" type="password" required minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} />
          <Input label="Street Address" id="reg-addr" required value={address} onChange={(e) => setAddress(e.target.value)} />
          <Input label="City" id="reg-city" required value={city} onChange={(e) => setCity(e.target.value)} />
          <Button type="submit" disabled={busy} style={{ width: "100%" }}>{busy ? "Creating..." : "Create Account"}</Button>
        </form>
      </div>
    </div>
  );
}

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const [token, setToken] = useState(params.get("token") || "");
  const [status, setStatus] = useState<string | null>(null);
  const [ok, setOk] = useState(false);

  const runVerify = async (raw: string) => {
    const res = await apiRequest("/api/v1/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token: raw }),
    });
    if (res.ok) {
      setOk(true);
      setStatus("Email verified. You can now sign in.");
    } else {
      setOk(false);
      setStatus(authErrorMessage(res.error?.code, res.error?.message || "Verification failed."));
    }
  };

  useEffect(() => {
    const fromUrl = params.get("token");
    if (fromUrl) {
      setToken(fromUrl);
      void runVerify(fromUrl);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const verify = async (e: FormEvent) => {
    e.preventDefault();
    await runVerify(token);
  };

  return (
    <div className="fb-container" style={{ maxWidth: 440, padding: "48px 16px" }}>
      <div className="fb-card">
        <h1 style={{ fontSize: 20, margin: "0 0 12px" }}>Verify Email</h1>
        {status && <p style={{ fontSize: 14, color: ok ? "#047857" : "var(--fb-danger)" }}>{status}</p>}
        <form onSubmit={verify}>
          <Input label="Verification Token" value={token} onChange={(e) => setToken(e.target.value)} required />
          <Button type="submit" style={{ width: "100%" }}>Verify Email</Button>
        </form>
        <div style={{ marginTop: 12, fontSize: 13 }}><Link to="/login">Go to Sign In</Link></div>
      </div>
    </div>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [done, setDone] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    await apiRequest("/api/v1/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
    setDone(true);
  };

  return (
    <div className="fb-container" style={{ maxWidth: 440, padding: "48px 16px" }}>
      <div className="fb-card">
        <h1 style={{ fontSize: 20, margin: "0 0 12px" }}>Forgot Password</h1>
        {done ? (
          <p style={{ fontSize: 14, color: "var(--fb-muted)" }}>If an account exists for that email, a reset link has been sent.</p>
        ) : (
          <form onSubmit={submit}>
            <Input label="Email Address" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            <Button type="submit" style={{ width: "100%" }}>Send Reset Link</Button>
          </form>
        )}
      </div>
    </div>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const [token, setToken] = useState(params.get("token") || "");
  const [newPassword, setNewPassword] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [ok, setOk] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const res = await apiRequest("/api/v1/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, new_password: newPassword }),
    });
    setOk(Boolean(res.ok));
    setMsg(res.ok ? "Password reset successfully. Please sign in." : authErrorMessage(res.error?.code, res.error?.message || "Reset failed."));
  };

  return (
    <div className="fb-container" style={{ maxWidth: 440, padding: "48px 16px" }}>
      <div className="fb-card">
        <h1 style={{ fontSize: 20, margin: "0 0 12px" }}>Reset Password</h1>
        {msg && <p style={{ fontSize: 14, color: ok ? "#047857" : "var(--fb-danger)" }}>{msg}</p>}
        <form onSubmit={submit}>
          <Input label="Reset Token" required value={token} onChange={(e) => setToken(e.target.value)} />
          <Input label="New Password" type="password" required minLength={10} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
          <Button type="submit" style={{ width: "100%" }}>Reset Password</Button>
        </form>
        <div style={{ marginTop: 12, fontSize: 13 }}><Link to="/login">Go to Sign In</Link></div>
      </div>
    </div>
  );
}
