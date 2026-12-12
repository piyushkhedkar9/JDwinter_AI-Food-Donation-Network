import { afterEach, describe, expect, it, vi } from "vitest";
import { getCurrentLocation } from "../lib/geolocation";

type SuccessHandler = (position: GeolocationPosition) => void;
type ErrorHandler = (error: GeolocationPositionError) => void;

describe("getCurrentLocation", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns browser coordinates", async () => {
    const getCurrentPosition = vi.fn((success: SuccessHandler) => {
      success({
        coords: { latitude: 21.1458, longitude: 79.0882 },
      } as GeolocationPosition);
    });
    vi.stubGlobal("navigator", { geolocation: { getCurrentPosition } });

    await expect(getCurrentLocation()).resolves.toEqual({ latitude: 21.1458, longitude: 79.0882 });
  });

  it("explains when location permission is denied", async () => {
    const getCurrentPosition = vi.fn((_success: SuccessHandler, error: ErrorHandler) => {
      error({ code: 1 } as GeolocationPositionError);
    });
    vi.stubGlobal("navigator", { geolocation: { getCurrentPosition } });

    await expect(getCurrentLocation()).rejects.toThrow(/permission was denied/i);
  });

  it("explains when browser location is unavailable", async () => {
    vi.stubGlobal("navigator", {});

    await expect(getCurrentLocation()).rejects.toThrow(/does not support location access/i);
  });
});
