let fbCurrentUser = null;

function fbAuthErrorMessage(res, fallback) {
    const code = res?.body?.error?.code;
    if (code === "INVALID_CREDENTIALS") return "Invalid email or password.";
    if (code === "EMAIL_UNVERIFIED") return "Please verify your email address before signing in.";
    if (code === "ACCOUNT_LOCKED") return "Account temporarily locked. Try again later.";
    if (code === "ACCOUNT_SUSPENDED") return "Account is suspended or inactive.";
    if (code === "VALIDATION_ERROR") return "Please enter a valid email and password.";
    if (code === "WEAK_PASSWORD") return res.body.error.message || "Password does not meet strength requirements.";
    if (code === "INVALID_TOKEN") return "This token is invalid or expired.";
    if (code === "MISSING_TOKEN") return "Verification token is required.";
    if (code === "EMAIL_EXISTS") return "An account with this email already exists.";
    return res?.body?.message || fallback || "Request failed.";
}

async function fbApi(url, options = {}) {
    const isFormData = options.body instanceof FormData;
    const headers = Object.assign({}, options.headers || {});
    if (!isFormData && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
    }
    const token = localStorage.getItem("foodbridge_token");
    if (token) {
        headers["Authorization"] = `Bearer ${token}`;
    }
    const resp = await fetch(url, Object.assign({}, options, { headers, credentials: "same-origin" }));
    const raw = await resp.json().catch(() => ({ ok: false, data: null, error: { message: "Invalid server response" } }));
    const normalized = {
        ok: Boolean(raw.ok),
        success: Boolean(raw.ok),
        data: raw.data ?? null,
        meta: raw.meta ?? null,
        message: raw.error?.message || (raw.ok ? "Success" : "Request failed"),
        error: raw.error ?? null,
    };
    return { ok: resp.ok && normalized.ok, status: resp.status, body: normalized };
}

function fbEsc(str) {
    return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function fbAlert(targetId, message, isSuccess = true) {
    const el = document.getElementById(targetId);
    if (!el) return;
    el.innerHTML = `<div class="alert ${isSuccess ? "alert-success" : "alert-danger"} py-2 small mb-3">${fbEsc(message)}</div>`;
}

function fbStatusBadge(status) {
    const slug = String(status || "available").toLowerCase().replace(/\s+/g, "-");
    return `<span class="status-badge status-${fbEsc(slug)}">${fbEsc(status)}</span>`;
}

async function fbLoadUser() {
    const res = await fbApi("/api/v1/auth/me");
    const workspaceMenu = document.getElementById("navWorkspaceMenu");
    const workspaceLabel = document.getElementById("navWorkspaceLabel");
    const myPortalLink = document.getElementById("navMyPortalLink");
    const loginBtn = document.getElementById("navLoginBtn");
    const regBtn = document.getElementById("navRegisterBtn");

    if (res.ok && res.body.success) {
        fbCurrentUser = res.body.data;
        if (workspaceLabel) {
            workspaceLabel.textContent = `${fbCurrentUser.full_name} (${fbCurrentUser.role.toUpperCase()})`;
        }
        if (myPortalLink) {
            myPortalLink.href = `/dashboard/${fbCurrentUser.role}`;
        }
        workspaceMenu?.classList.remove("d-none");
        loginBtn?.classList.add("d-none");
        regBtn?.classList.add("d-none");
    } else {
        fbCurrentUser = null;
        workspaceMenu?.classList.add("d-none");
        loginBtn?.classList.remove("d-none");
        regBtn?.classList.remove("d-none");
    }
    return fbCurrentUser;
}

async function fbLogout() {
    await fbApi("/api/v1/auth/logout", { method: "POST" });
    localStorage.removeItem("foodbridge_token");
    window.location.href = "/login";
}

function fbToggleDemoSwitcher() {
    const panel = document.getElementById("demoSwitcherPanel");
    if (!panel) return;
    panel.classList.toggle("d-none");
}

async function fbQuickDemoSwitch(email, password, redirectUrl) {
    const statusEl = document.getElementById("demoSwitcherStatus");
    if (statusEl) statusEl.textContent = "Signing in...";
    const res = await fbApi("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
    });
    if (res.ok && res.body.success) {
        localStorage.setItem("foodbridge_token", res.body.data.token);
        window.location.href = redirectUrl;
    } else if (statusEl) {
        statusEl.textContent = res.body.message || "Switch failed";
    }
}

function fbGetCurrentPosition(onSuccess, onError = (message) => alert(message)) {
    const localHosts = ["localhost", "127.0.0.1", "::1"];
    if (window.isSecureContext === false && !localHosts.includes(window.location.hostname)) {
        onError("Location requires HTTPS or localhost. Open the app over HTTPS or use localhost.");
        return;
    }
    if (!navigator.geolocation) {
        onError("This browser does not support location access.");
        return;
    }

    navigator.geolocation.getCurrentPosition(
        onSuccess,
        (error) => {
            const message = error.code === 1
                ? "Location permission was denied. Allow location access in your browser settings."
                : error.code === 2
                    ? "Your location is unavailable. Check device location services and try again."
                    : "Location request timed out. Please try again.";
            onError(message);
        },
        { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 }
    );
}

function fbAddTileLayerWithFallback(map, mapElement) {
    const element = typeof mapElement === "string" ? document.getElementById(mapElement) : mapElement;
    const layer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 19,
    });
    layer.on("tileerror", () => {
        if (!element || element.querySelector("[data-map-tile-fallback]")) return;
        const fallback = document.createElement("div");
        fallback.dataset.mapTileFallback = "true";
        fallback.setAttribute("role", "status");
        fallback.textContent = "Map tiles are unavailable. Location coordinates remain usable.";
        Object.assign(fallback.style, {
            position: "absolute",
            zIndex: "1000",
            left: "10px",
            bottom: "10px",
            padding: "6px 10px",
            borderRadius: "6px",
            background: "#fff",
            color: "#475569",
            fontSize: "12px",
        });
        element.appendChild(fallback);
    });
    layer.addTo(map);
    return layer;
}

function detectGeo(latId, lngId) {
    fbGetCurrentPosition((pos) => {
        const lat = document.getElementById(latId);
        const lng = document.getElementById(lngId);
        if (!lat || !lng) {
            alert("Could not find the coordinate fields on this page.");
            return;
        }
        lat.value = pos.coords.latitude.toFixed(6);
        lng.value = pos.coords.longitude.toFixed(6);
    });
}

function fbSwitchTab(tabId, btnEl) {
    document.querySelectorAll(".dash-section").forEach((s) => s.classList.add("d-none"));
    document.getElementById(tabId)?.classList.remove("d-none");
    document.querySelectorAll(".sidebar-link").forEach((b) => b.classList.remove("active"));
    btnEl?.classList.add("active");
    window.setTimeout(() => window.dispatchEvent(new Event("resize")), 120);
}

async function fbLoadNotifications(targetId) {
    const box = document.getElementById(targetId);
    if (!box) return;
    const res = await fbApi("/api/v1/notifications");
    if (!res.ok || !res.body.success) return;
    const notes = res.body.data || [];
    if (!notes.length) {
        box.innerHTML = `<p class="small text-secondary mb-0">No notifications yet.</p>`;
        return;
    }
    box.innerHTML = notes
        .map(
            (n) => `
        <div class="border-bottom py-2">
            <div class="d-flex justify-content-between">
                <strong class="small">${fbEsc(n.title)}</strong>
                <span class="small text-secondary">${fbEsc(n.created_at.slice(0, 16).replace("T", " "))}</span>
            </div>
            <div class="small text-secondary">${fbEsc(n.message)}</div>
        </div>`
        )
        .join("");
}

async function fbChangePassword(curId, newId, alertId) {
    const res = await fbApi("/api/v1/auth/password", {
        method: "PATCH",
        body: JSON.stringify({
            current_password: document.getElementById(curId).value,
            new_password: document.getElementById(newId).value,
        }),
    });
    fbAlert(alertId, res.body.message, res.ok && res.body.success);
}

document.addEventListener("DOMContentLoaded", fbLoadUser);
