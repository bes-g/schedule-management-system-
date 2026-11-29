/**
 * Framework-agnostic login validation, status mapping, and password visibility helpers
 * used by LoginPage and unit tests.
 */

export const EMPTY_PASSWORD_MESSAGE = 'Enter the password to continue.';
export const CHECKING_MESSAGE = 'Checking...';
export const WRONG_PASSWORD_MESSAGE = 'That password is not right. Please try again.';
export const RATE_LIMIT_FALLBACK_MESSAGE = 'Too many sign-in attempts. Please wait a moment and try again.';
export const GENERIC_ERROR_MESSAGE = 'Unable to sign in right now. Please try again.';
export const SUCCESS_DELAY_MS = 600;

export type LoginStatusKind = 'neutral' | 'error';

export interface LoginAttemptOutcome {
  ok: boolean;
  statusKind: LoginStatusKind;
  message: string;
  shouldFocusPassword: boolean;
  shouldShake: boolean;
}

export interface LoginErrorLike {
  status?: number;
  message?: string;
}

/** Toggle password input type and matching ARIA button state. */
export function getPasswordVisibilityState(showPassword: boolean): {
  inputType: 'password' | 'text';
  buttonLabel: 'Show' | 'Hide';
  ariaPressed: boolean;
} {
  return showPassword
    ? { inputType: 'text', buttonLabel: 'Hide', ariaPressed: true }
    : { inputType: 'password', buttonLabel: 'Show', ariaPressed: false };
}

/** Map an authentication error to a plain-language user message without leaking details. */
export function mapLoginErrorMessage(err: unknown): string {
  const apiErr = (typeof err === 'object' && err !== null ? err : {}) as LoginErrorLike;
  if (apiErr.status === 401 || apiErr.status === 403 || apiErr.status === 422) {
    return WRONG_PASSWORD_MESSAGE;
  }
  if (apiErr.status === 429) {
    const raw = typeof apiErr.message === 'string' ? apiErr.message.trim() : '';
    if (raw && !raw.startsWith('{') && !raw.startsWith('[')) {
      return raw;
    }
    return RATE_LIMIT_FALLBACK_MESSAGE;
  }
  return GENERIC_ERROR_MESSAGE;
}

/** Validate and execute an admin login attempt, waiting SUCCESS_DELAY_MS on success before completing. */
export async function executeLoginAttempt(params: {
  password: string;
  loginRequest: (password: string) => Promise<unknown>;
  onChecking?: () => void;
  onSuccessEffect?: () => void;
  onFailureEffect?: () => void;
  waitMs?: (ms: number) => Promise<void>;
  successDelayMs?: number;
}): Promise<LoginAttemptOutcome> {
  const {
    password,
    loginRequest,
    onChecking,
    onSuccessEffect,
    onFailureEffect,
    waitMs = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
    successDelayMs = SUCCESS_DELAY_MS,
  } = params;

  if (!password) {
    return {
      ok: false,
      statusKind: 'error',
      message: EMPTY_PASSWORD_MESSAGE,
      shouldFocusPassword: true,
      shouldShake: false,
    };
  }

  onChecking?.();

  try {
    await loginRequest(password);
    onSuccessEffect?.();
    await waitMs(successDelayMs);
    return {
      ok: true,
      statusKind: 'neutral',
      message: CHECKING_MESSAGE,
      shouldFocusPassword: false,
      shouldShake: false,
    };
  } catch (err) {
    onFailureEffect?.();
    return {
      ok: false,
      statusKind: 'error',
      message: mapLoginErrorMessage(err),
      shouldFocusPassword: false,
      shouldShake: true,
    };
  }
}
