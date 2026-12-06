import React, { useEffect, useState } from 'react';
import { api, ApiError } from '../lib/api';
import type { ChangeRequest, TeacherNotification } from '../types';

export function TeacherPortalPage() {
  const [teacherName, setTeacherName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [requestText, setRequestText] = useState('');
  const [requests, setRequests] = useState<ChangeRequest[]>([]);
  const [notifications, setNotifications] = useState<TeacherNotification[]>([]);
  const [expandedNotice, setExpandedNotice] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function loadPortal() {
    const [myRequests, myNotifications] = await Promise.all([
      api.getMyChangeRequests(),
      api.getMyNotifications(),
    ]);
    setRequests(myRequests);
    setNotifications(myNotifications);
  }

  useEffect(() => {
    api.getAuthStatus()
      .then(async (auth) => {
        if (auth.authenticated && auth.role === 'teacher') {
          setTeacherName(auth.username || 'Teacher');
          await loadPortal();
        }
      })
      .catch(() => setError('Could not check your sign-in status.'))
      .finally(() => setLoading(false));
  }, []);

  async function handleLogin(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    try {
      const auth = await api.teacherLogin(email, password);
      setTeacherName(auth.username || 'Teacher');
      setPassword('');
      await loadPortal();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not sign in.');
    }
  }

  async function handleSubmitRequest(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    try {
      await api.createMyChangeRequest(requestText);
      setRequestText('');
      await loadPortal();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not submit the request.');
    }
  }

  async function openNotification(notification: TeacherNotification) {
    setExpandedNotice(expandedNotice === notification.id ? null : notification.id);
    if (notification.is_read) return;
    try {
      const updated = await api.markMyNotificationRead(notification.id);
      setNotifications((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not mark the notice as read.');
    }
  }

  async function handleLogout() {
    await api.logout();
    setTeacherName('');
    setRequests([]);
    setNotifications([]);
  }

  const unreadCount = notifications.filter((notification) => !notification.is_read).length;

  if (loading) {
    return <main className="flex min-h-screen items-center justify-center text-sm text-slate-500">Loading…</main>;
  }

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-10 text-slate-900 dark:bg-slate-950 dark:text-white">
      <div className="mx-auto max-w-3xl space-y-6">
        <header className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">Teacher change requests</h1>
            {teacherName && <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Signed in as {teacherName}</p>}
          </div>
          {teacherName && (
            <button type="button" onClick={() => void handleLogout()} className="text-sm font-semibold text-emerald-700 hover:underline">
              Sign out
            </button>
          )}
        </header>

        {error && <p role="alert" className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">{error}</p>}

        {!teacherName ? (
          <form onSubmit={handleLogin} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-lg font-semibold">Teacher sign in</h2>
            <label className="block text-sm font-medium">
              Email
              <input required type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 dark:border-slate-700" />
            </label>
            <label className="block text-sm font-medium">
              Password
              <input required type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 dark:border-slate-700" />
            </label>
            <button type="submit" className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white">Sign in</button>
            <a href="/" className="ml-4 text-sm text-emerald-700 hover:underline">Admin sign in</a>
          </form>
        ) : (
          <>
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <h2 className="font-semibold">Notifications <span className="ml-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200">{unreadCount} unread</span></h2>
              {notifications.length === 0 ? <p className="mt-3 text-sm text-slate-500">No notifications yet.</p> : (
                <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
                  {notifications.map((notice) => (
                    <li key={notice.id}>
                      <button type="button" onClick={() => void openNotification(notice)} className="flex w-full items-center justify-between gap-3 py-3 text-left">
                        <span className="text-sm">{notice.status === 'approved' ? 'Your request was approved' : 'Your request was rejected'} (request #{notice.change_request_id})</span>
                        {!notice.is_read && <span aria-label="Unread" className="h-2.5 w-2.5 rounded-full bg-emerald-600" />}
                      </button>
                      {expandedNotice === notice.id && notice.note && <p className="pb-3 text-sm text-slate-600 dark:text-slate-300">{notice.note}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <h2 className="font-semibold">Submit a change request</h2>
              <form onSubmit={handleSubmitRequest} className="mt-3 space-y-3">
                <textarea required maxLength={2000} value={requestText} onChange={(event) => setRequestText(event.target.value)} rows={3} placeholder="Describe the requested change" className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700" />
                <button type="submit" className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white">Submit request</button>
              </form>
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <h2 className="font-semibold">My requests</h2>
              {requests.length === 0 ? <p className="mt-3 text-sm text-slate-500">You have not submitted any requests.</p> : (
                <ul className="mt-3 space-y-3">
                  {requests.map((request) => (
                    <li key={request.id} className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
                      <div className="flex items-center justify-between gap-3">
                        <span className="text-sm">{request.request_text}</span>
                        <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold capitalize dark:bg-slate-800">{request.status}</span>
                      </div>
                      {request.note && <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">Decision note: {request.note}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </div>
    </main>
  );
}
