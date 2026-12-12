import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, useLocation } from "react-router-dom";
import { setAccessToken } from "../lib/api";
import { LoginPage } from "../pages/AuthPages";

function CurrentPath() {
  return <span>{useLocation().pathname}</span>;
}

function apiResponse(status: number, body: unknown): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response;
}

describe("login page", () => {
  beforeEach(() => {
    setAccessToken(null);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows invalid credentials rather than an email verification prompt", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        apiResponse(401, {
          ok: false,
          data: null,
          error: { code: "INVALID_CREDENTIALS", message: "Invalid email or password." },
        })
      )
    );
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "admin@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));

    expect(await screen.findByText("Invalid email or password.")).toBeInTheDocument();
    expect(screen.queryByText(/Your password is correct/)).not.toBeInTheDocument();
  });

  it("shows verification guidance only when the server confirms the account is unverified", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        apiResponse(403, {
          ok: false,
          data: null,
          error: { code: "EMAIL_UNVERIFIED", message: "Please verify your email address before signing in." },
        })
      )
    );
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "person@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));

    expect(await screen.findByText("Please verify your email address before signing in.")).toBeInTheDocument();
    expect(screen.getByText(/Your password is correct/)).toBeInTheDocument();
  });

  it("explains how to restore demo accounts when demo sign-in credentials are unavailable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        apiResponse(401, {
          ok: false,
          data: null,
          error: { code: "INVALID_CREDENTIALS", message: "Invalid email or password." },
        })
      )
    );
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: "NGO demo" }));

    expect(await screen.findByText(/flask --app run seed-demo/)).toBeInTheDocument();
  });

  it("signs into the admin dashboard directly with a seeded admin demo account", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      apiResponse(200, {
        ok: true,
        data: { token: "admin-token", user: { role: "admin" } },
        error: null,
      })
    );
    vi.stubGlobal("fetch", fetchMock);
    render(
      <MemoryRouter>
        <CurrentPath />
        <LoginPage />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: "Admin demo" }));

    expect(await screen.findByText("/dashboard/admin")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/auth/login");
  });
});
