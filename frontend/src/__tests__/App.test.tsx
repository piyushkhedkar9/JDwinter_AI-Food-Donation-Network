import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { Badge, Button, EmptyState } from "../components/ui";

globalThis.fetch = vi.fn(() =>
  Promise.resolve({
    ok: false,
    status: 401,
    json: () => Promise.resolve({ ok: false, data: null, error: { code: "UNAUTHORIZED", message: "Not signed in" } }),
  } as Response)
);

describe("FoodBridge React App", () => {
  it("renders landing hero, pillars, and navigation links", () => {
    render(<App />);
    expect(screen.getAllByText(/FoodBridge/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/Explore Live Donations/i)).toBeInTheDocument();
    expect(screen.getByText(/15-Minute Rapid Dispatch/i)).toBeInTheDocument();
    expect(screen.getByText(/Food Safety & Shelf-Life Verified/i)).toBeInTheDocument();
  });

  it("renders design system components cleanly", () => {
    render(
      <div>
        <Button>Submit</Button>
        <Badge status="Available" />
        <EmptyState title="Nothing here" description="Try again later." />
      </div>
    );
    expect(screen.getByText("Submit")).toBeInTheDocument();
    expect(screen.getByText("Available")).toBeInTheDocument();
    expect(screen.getByText("Nothing here")).toBeInTheDocument();
  });
});
