/**
 * Framework-agnostic login validation, status mapping, and password visibility helpers.
 * Ported from the previous scheduler so the sign-in card keeps the same messages and timing.
 */

export const EMPTY_EMAIL_MESSAGE = "Enter your email to continue.";
export const EMPTY_PASSWORD_MESSAGE = "Enter the password to continue.";
export const CHECKING_MESSAGE = "Checking...";
export const WRONG_PASSWORD_MESSAGE = "That password is not right. Please try again.";
export const RATE_LIMIT_FALLBACK_MESSAGE =
  "Too many sign-in attempts. Please wait a moment and try again.";
export const GENERIC_ERROR_MESSAGE = "Unable to sign in right now. Please try again.";
export const SUCCESS_DELAY_MS = 600;

export type LoginStatusKind = "neutral" | "error";

export interface LoginAttemptOutcome {
  ok: boolean;
  statusKind: LoginStatusKind;
  message: string;
  shouldFocusEmail: boolean;
  shouldFocusPassword: boolean;
  shouldShake: boolean;
}

export interface LoginErrorLike {
  status?: number;
  message?: string;
}

/** Toggle password input type and matching ARIA button state. */
export function getPasswordVisibilityState(showPassword: boolean): {
  inputType: "password" | "text";
  buttonLabel: "Show" | "Hide";
  ariaPressed: boolean;
} {
  return showPassword
    ? { inputType: "text", buttonLabel: "Hide", ariaPressed: true }
    : { inputType: "password", buttonLabel: "Show", ariaPressed: false };
}

/** Map an authentication error to a plain-language user message without leaking details. */
export function mapLoginErrorMessage(err: unknown): string {
  const apiErr = (typeof err === "object" && err !== null ? err : {}) as LoginErrorLike;
  if (apiErr.status === 401 || apiErr.status === 403 || apiErr.status === 422) {
    return WRONG_PASSWORD_MESSAGE;
  }
  if (apiErr.status === 429) {
    const raw = typeof apiErr.message === "string" ? apiErr.message.trim() : "";
    if (raw && !raw.startsWith("{") && !raw.startsWith("[")) {
      return raw;
    }
    return RATE_LIMIT_FALLBACK_MESSAGE;
  }
  return GENERIC_ERROR_MESSAGE;
}

function invalid(
  message: string,
  focus: "email" | "password",
): LoginAttemptOutcome {
  return {
    ok: false,
    statusKind: "error",
    message,
    shouldFocusEmail: focus === "email",
    shouldFocusPassword: focus === "password",
    shouldShake: false,
  };
}

/** Validate and execute a login attempt, waiting SUCCESS_DELAY_MS on success before completing. */
export async function executeLoginAttempt(params: {
  email: string;
  password: string;
  loginRequest: (email: string, password: string) => Promise<unknown>;
  onChecking?: () => void;
  onSuccessEffect?: () => void;
  onFailureEffect?: () => void;
  waitMs?: (ms: number) => Promise<void>;
  successDelayMs?: number;
}): Promise<LoginAttemptOutcome> {
  const {
    email,
    password,
    loginRequest,
    onChecking,
    onSuccessEffect,
    onFailureEffect,
    waitMs = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
    successDelayMs = SUCCESS_DELAY_MS,
  } = params;

  if (!email.trim()) {
    return invalid(EMPTY_EMAIL_MESSAGE, "email");
  }
  if (!password) {
    return invalid(EMPTY_PASSWORD_MESSAGE, "password");
  }

  onChecking?.();

  try {
    await loginRequest(email.trim(), password);
    onSuccessEffect?.();
    await waitMs(successDelayMs);
    return {
      ok: true,
      statusKind: "neutral",
      message: CHECKING_MESSAGE,
      shouldFocusEmail: false,
      shouldFocusPassword: false,
      shouldShake: false,
    };
  } catch (err) {
    onFailureEffect?.();
    return {
      ok: false,
      statusKind: "error",
      message: mapLoginErrorMessage(err),
      shouldFocusEmail: false,
      shouldFocusPassword: false,
      shouldShake: true,
    };
  }
}
