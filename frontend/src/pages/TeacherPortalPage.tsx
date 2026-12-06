import React, { useEffect, useState } from 'react';
import { api, ApiError } from '../lib/api';
import type { SessionSuggestion, TeacherPortalSession } from '../types';

const DAY_NAMES: Record<string, string> = {
  mon: 'Monday',
  tue: 'Tuesday',
  wed: 'Wednesday',
  thu: 'Thursday',
  fri: 'Friday',
  sat: 'Saturday',
  sun: 'Sunday',
};

export function TeacherPortalPage() {
  const [teacherName, setTeacherName] = useState('');
  const [password, setPassword] = useState('');
  const [authenticated, setAuthenticated] = useState(false);
  const [sessions, setSessions] = useState<TeacherPortalSession[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [suggestions, setSuggestions] = useState<SessionSuggestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadSessions() {
    const data = await api.getMySessions();
    setSessions(data);
    setAuthenticated(true);
  }

  useEffect(() => {
    async function checkSession() {
      try {
        const status = await api.getTeacherAuthStatus();
        if (status.authenticated) await loadSessions();
      } catch {
        setError('Could not check your teacher session.');
      } finally {
        setLoading(false);
      }
    }
    void checkSession();
  }, []);

  async function handleLogin(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.teacherLogin(teacherName, password);
      setPassword('');
      await loadSessions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Teacher sign-in failed.');
    } finally {
      setLoading(false);
    }
  }

  async function handleSuggestions(sessionId: number) {
    setSelectedId(sessionId);
    setSuggestions([]);
    setError(null);
    try {
      setSuggestions(await api.getSessionSuggestions(sessionId));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load suggestions.');
    }
  }

  async function handleLogout() {
    await api.teacherLogout();
    setAuthenticated(false);
    setSessions([]);
    setSelectedId(null);
    setSuggestions([]);
  }

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-10 text-slate-900 dark:bg-slate-950 dark:text-white">
      <div className="mx-auto max-w-4xl space-y-6">
        <header className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">Teacher Schedule</h1>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              View your published sessions and conflict-free room and time options.
            </p>
          </div>
          {authenticated && (
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-white dark:border-slate-700 dark:hover:bg-slate-900"
            >
              Sign out
            </button>
          )}
        </header>

        {error && (
          <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="rounded-xl bg-white p-8 text-center text-sm text-slate-500 dark:bg-slate-900">
            Loading…
          </div>
        ) : !authenticated ? (
          <form
            onSubmit={handleLogin}
            className="mx-auto max-w-md space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div>
              <label htmlFor="teacher-name" className="mb-1 block text-sm font-medium">Teacher name</label>
              <input
                id="teacher-name"
                required
                autoComplete="username"
                value={teacherName}
                onChange={(event) => setTeacherName(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 dark:border-slate-700"
              />
            </div>
            <div>
              <label htmlFor="teacher-password" className="mb-1 block text-sm font-medium">Password</label>
              <input
                id="teacher-password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 dark:border-slate-700"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-500"
            >
              Sign in
            </button>
          </form>
        ) : sessions.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900">
            You have no sessions in the published schedule.
          </div>
        ) : (
          <section className="space-y-3">
            {sessions.map((session) => (
              <article
                key={session.id}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="font-semibold">{session.course_code} — {session.course_title}</h2>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                      {DAY_NAMES[session.day] || session.day} · {session.slot_label} · Room {session.room_name}
                      {' · '}Year {session.year}, Section {session.section_label}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleSuggestions(session.id)}
                    className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-500"
                  >
                    Find available options
                  </button>
                </div>
                {selectedId === session.id && (
                  <div className="mt-4 border-t border-slate-100 pt-4 dark:border-slate-800">
                    <h3 className="text-sm font-semibold">Conflict-free options</h3>
                    {suggestions.length ? (
                      <ul className="mt-2 grid gap-2 sm:grid-cols-2">
                        {suggestions.map((suggestion) => (
                          <li
                            key={`${suggestion.day}-${suggestion.slot_id}-${suggestion.room_id}`}
                            className="rounded-lg bg-slate-50 px-3 py-2 text-sm dark:bg-slate-800"
                          >
                            {DAY_NAMES[suggestion.day] || suggestion.day} · {suggestion.slot_label} · Room{' '}
                            {suggestion.room_name}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-2 text-sm text-slate-500">No free combinations are available.</p>
                    )}
                  </div>
                )}
              </article>
            ))}
          </section>
        )}
      </div>
    </main>
  );
}
