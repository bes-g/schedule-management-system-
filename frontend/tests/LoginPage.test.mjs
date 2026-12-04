import assert from 'node:assert/strict';
import test from 'node:test';
import {
  CHECKING_MESSAGE,
  EMPTY_PASSWORD_MESSAGE,
  RATE_LIMIT_FALLBACK_MESSAGE,
  SUCCESS_DELAY_MS,
  WRONG_PASSWORD_MESSAGE,
  executeLoginAttempt,
  getPasswordVisibilityState,
} from '../src/pages/loginAuth.ts';

test('empty password shows validation prompt, focuses input, and skips server call', async () => {
  let called = false;
  let checkingCalled = false;

  const outcome = await executeLoginAttempt({
    password: '',
    loginRequest: async () => {
      called = true;
    },
    onChecking: () => {
      checkingCalled = true;
    },
  });

  assert.equal(called, false);
  assert.equal(checkingCalled, false);
  assert.equal(outcome.ok, false);
  assert.equal(outcome.statusKind, 'error');
  assert.equal(outcome.message, EMPTY_PASSWORD_MESSAGE);
  assert.equal(outcome.shouldFocusPassword, true);
  assert.equal(outcome.shouldShake, false);
});

test('wrong password shows Checking... then safe error message and triggers card shake', async () => {
  const events = [];
  const authError = Object.assign(new Error('Incorrect admin password.'), { status: 401 });

  const outcome = await executeLoginAttempt({
    password: 'wrong-password',
    loginRequest: async () => {
      events.push('request');
      throw authError;
    },
    onChecking: () => {
      events.push(`checking:${CHECKING_MESSAGE}`);
    },
    onFailureEffect: () => {
      events.push('failure-effect');
    },
  });

  assert.deepEqual(events, [`checking:${CHECKING_MESSAGE}`, 'request', 'failure-effect']);
  assert.equal(outcome.ok, false);
  assert.equal(outcome.statusKind, 'error');
  assert.equal(outcome.message, WRONG_PASSWORD_MESSAGE);
  assert.equal(outcome.shouldFocusPassword, false);
  assert.equal(outcome.shouldShake, true);
});

test('rate-limited response (429) surfaces plain server message or fallback', async () => {
  const rateErr = Object.assign(new Error('Too many attempts. Wait 30 seconds.'), { status: 429 });
  const outcome = await executeLoginAttempt({
    password: 'any',
    loginRequest: async () => {
      throw rateErr;
    },
  });
  assert.equal(outcome.ok, false);
  assert.equal(outcome.message, 'Too many attempts. Wait 30 seconds.');

  const jsonErr = Object.assign(new Error('{"detail":"blocked"}'), { status: 429 });
  const fallbackOutcome = await executeLoginAttempt({
    password: 'any',
    loginRequest: async () => {
      throw jsonErr;
    },
  });
  assert.equal(fallbackOutcome.message, RATE_LIMIT_FALLBACK_MESSAGE);
});

test('successful sign-in plays ~600ms success effect before completing', async () => {
  const timeline = [];

  const outcome = await executeLoginAttempt({
    password: 'valid-password',
    loginRequest: async (pw) => {
      assert.equal(pw, 'valid-password');
      timeline.push('login-ok');
      return { authenticated: true };
    },
    onChecking: () => {
      timeline.push('checking');
    },
    onSuccessEffect: () => {
      timeline.push('success-effect');
    },
    waitMs: async (ms) => {
      timeline.push(`wait:${ms}`);
    },
  });

  assert.equal(outcome.ok, true);
  assert.deepEqual(timeline, ['checking', 'login-ok', 'success-effect', `wait:${SUCCESS_DELAY_MS}`]);
});

test('Show/Hide password toggle switches field type and aria-pressed state', () => {
  assert.deepEqual(getPasswordVisibilityState(false), {
    inputType: 'password',
    buttonLabel: 'Show',
    ariaPressed: false,
  });

  assert.deepEqual(getPasswordVisibilityState(true), {
    inputType: 'text',
    buttonLabel: 'Hide',
    ariaPressed: true,
  });
});
