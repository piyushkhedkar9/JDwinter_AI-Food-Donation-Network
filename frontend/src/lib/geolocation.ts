export interface Coordinates {
  latitude: number;
  longitude: number;
}

export function getCurrentLocation(): Promise<Coordinates> {
  const localhost = ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname);
  if (window.isSecureContext === false && !localhost) {
    return Promise.reject(new Error("Location access requires HTTPS or localhost."));
  }
  if (!navigator.geolocation) {
    return Promise.reject(new Error("This browser does not support location access."));
  }

  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ latitude: coords.latitude, longitude: coords.longitude }),
      (error) => {
        const message =
          error.code === 1
            ? "Location permission was denied. Allow location access in your browser settings."
            : error.code === 2
              ? "Your location is unavailable. Check device location services and try again."
              : "Location request timed out. Please try again.";
        reject(new Error(message));
      },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 }
    );
  });
}
