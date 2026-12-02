import { describe, expect, it } from "vitest";
import {
  CHECKING_MESSAGE,
  EMPTY_EMAIL_MESSAGE,
  EMPTY_PASSWORD_MESSAGE,
  RATE_LIMIT_FALLBACK_MESSAGE,
  SUCCESS_DELAY_MS,
  WRONG_PASSWORD_MESSAGE,
  executeLoginAttempt,
  getPasswordVisibilityState,
} from "./login-auth";

describe("executeLoginAttempt", () => {
  it("empty email shows a validation prompt, focuses email, and skips the server", async () => {
    let called = false;
    const outcome = await executeLoginAttempt({
      email: "   ",
      password: "secret",
      loginRequest: async () => {
        called = true;
      },
    });

    expect(called).toBe(false);
    expect(outcome.ok).toBe(false);
    expect(outcome.statusKind).toBe("error");
    expect(outcome.message).toBe(EMPTY_EMAIL_MESSAGE);
    expect(outcome.shouldFocusEmail).toBe(true);
    expect(outcome.shouldFocusPassword).toBe(false);
    expect(outcome.shouldShake).toBe(false);
  });

  it("empty password shows a validation prompt, focuses the password, and skips the server", async () => {
    let called = false;
    let checkingCalled = false;
    const outcome = await executeLoginAttempt({
      email: "admin@mech.local",
      password: "",
      loginRequest: async () => {
        called = true;
      },
      onChecking: () => {
        checkingCalled = true;
      },
    });

    expect(called).toBe(false);
    expect(checkingCalled).toBe(false);
    expect(outcome.ok).toBe(false);
    expect(outcome.statusKind).toBe("error");
    expect(outcome.message).toBe(EMPTY_PASSWORD_MESSAGE);
    expect(outcome.shouldFocusPassword).toBe(true);
    expect(outcome.shouldShake).toBe(false);
  });

  it("wrong password shows Checking... then a safe error and asks for a card shake", async () => {
    const events: string[] = [];
    const authError = Object.assign(new Error("Incorrect admin password."), { status: 401 });

    const outcome = await executeLoginAttempt({
      email: "admin@mech.local",
      password: "wrong-password",
      loginRequest: async () => {
        events.push("request");
        throw authError;
      },
      onChecking: () => {
        events.push(`checking:${CHECKING_MESSAGE}`);
      },
      onFailureEffect: () => {
        events.push("failure-effect");
      },
    });

    expect(events).toEqual([`checking:${CHECKING_MESSAGE}`, "request", "failure-effect"]);
    expect(outcome.ok).toBe(false);
    expect(outcome.statusKind).toBe("error");
    expect(outcome.message).toBe(WRONG_PASSWORD_MESSAGE);
    expect(outcome.shouldFocusPassword).toBe(false);
    expect(outcome.shouldShake).toBe(true);
  });

  it("rate-limited response surfaces a plain server message or the fallback", async () => {
    const rateErr = Object.assign(new Error("Too many attempts. Wait 30 seconds."), { status: 429 });
    const outcome = await executeLoginAttempt({
      email: "admin@mech.local",
      password: "any",
      loginRequest: async () => {
        throw rateErr;
      },
    });
    expect(outcome.ok).toBe(false);
    expect(outcome.message).toBe("Too many attempts. Wait 30 seconds.");

    const jsonErr = Object.assign(new Error('{"detail":"blocked"}'), { status: 429 });
    const fallbackOutcome = await executeLoginAttempt({
      email: "admin@mech.local",
      password: "any",
      loginRequest: async () => {
        throw jsonErr;
      },
    });
    expect(fallbackOutcome.message).toBe(RATE_LIMIT_FALLBACK_MESSAGE);
  });

  it("successful sign-in waits before completing", async () => {
    const timeline: string[] = [];
    const outcome = await executeLoginAttempt({
      email: "  admin@mech.local  ",
      password: "valid-password",
      loginRequest: async (email, password) => {
        expect(email).toBe("admin@mech.local");
        expect(password).toBe("valid-password");
        timeline.push("login-ok");
        return { authenticated: true };
      },
      onChecking: () => {
        timeline.push("checking");
      },
      onSuccessEffect: () => {
        timeline.push("success-effect");
      },
      waitMs: async (ms) => {
        timeline.push(`wait:${ms}`);
      },
    });

    expect(outcome.ok).toBe(true);
    expect(timeline).toEqual(["checking", "login-ok", "success-effect", `wait:${SUCCESS_DELAY_MS}`]);
  });
});

describe("getPasswordVisibilityState", () => {
  it("switches the field type and aria-pressed state", () => {
    expect(getPasswordVisibilityState(false)).toEqual({
      inputType: "password",
      buttonLabel: "Show",
      ariaPressed: false,
    });
    expect(getPasswordVisibilityState(true)).toEqual({
      inputType: "text",
      buttonLabel: "Hide",
      ariaPressed: true,
    });
  });
});
