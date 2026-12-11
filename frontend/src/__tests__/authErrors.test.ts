import { describe, expect, it } from "vitest";
import { authErrorMessage } from "../lib/authErrors";

describe("authErrorMessage", () => {
  it("shows invalid credentials instead of verify-email for bad logins", () => {
    expect(authErrorMessage("INVALID_CREDENTIALS")).toBe("Invalid email or password.");
    expect(authErrorMessage("EMAIL_UNVERIFIED")).toBe("Please verify your email address before signing in.");
    expect(authErrorMessage("ACCOUNT_LOCKED")).toMatch(/locked/i);
  });
});
