export function authErrorMessage(code?: string | null, fallback?: string): string {
  switch (code) {
    case "INVALID_CREDENTIALS":
      return "Invalid email or password.";
    case "EMAIL_UNVERIFIED":
      return "Please verify your email address before signing in.";
    case "ACCOUNT_LOCKED":
      return "Account temporarily locked. Try again later.";
    case "ACCOUNT_SUSPENDED":
      return "Account is suspended or inactive.";
    case "VALIDATION_ERROR":
      return "Please enter a valid email and password.";
    case "WEAK_PASSWORD":
      return "Password must be at least 10 characters with a letter and a digit.";
    case "INVALID_TOKEN":
      return "This token is invalid or expired.";
    case "MISSING_TOKEN":
      return "A verification token is required.";
    case "EMAIL_EXISTS":
      return "An account with this email already exists.";
    case "NETWORK_ERROR":
      return "Unable to reach the server.";
    default:
      return fallback || "Request failed.";
  }
}
