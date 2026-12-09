import React, { useEffect, useState } from 'react';
import { KeyRound, Upload, UserPlus } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { AppUser } from '../types';

interface RevealedPassword {
  label: string;
  password: string;
}

export function UsersPage() {
  const [users, setUsers] = useState<AppUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revealed, setRevealed] = useState<RevealedPassword[]>([]);
  const [bulkErrors, setBulkErrors] = useState<{ row: number; message: string }[]>([]);

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<'teacher' | 'student'>('student');
  const [csvText, setCsvText] = useState('');
  const [busy, setBusy] = useState(false);

  async function load() {
    setLoading(true);
    try {
      setUsers(await api.getUsers());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load users.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const created = await api.inviteUser({ name: name.trim(), email: email.trim(), role });
      setName('');
      setEmail('');
      if (created.temporary_password) {
        setRevealed([
          { label: `${created.name} (${created.email})`, password: created.temporary_password },
        ]);
      }
      setBulkErrors([]);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not invite that person.');
    } finally {
      setBusy(false);
    }
  }

  async function handleBulk(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const result = await api.bulkCreateStudents(csvText);
      setRevealed(
        result.created
          .filter((user) => user.temporary_password)
          .map((user) => ({
            label: `${user.name} (${user.email})`,
            password: user.temporary_password as string,
          })),
      );
      setBulkErrors(result.errors);
      setCsvText('');
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not create students from that CSV.');
    } finally {
      setBusy(false);
    }
  }

  function handleFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setCsvText(typeof reader.result === 'string' ? reader.result : '');
    };
    reader.readAsText(file);
    event.target.value = '';
  }

  async function handleReset(user: AppUser) {
    setError(null);
    setBusy(true);
    try {
      const result = await api.resetUserPassword(user.id);
      setRevealed([{ label: `${user.name} (${user.email})`, password: result.password }]);
      setBulkErrors([]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reset that password.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Users</h1>
        <p className="mt-1 text-sm text-slate-500">
          Invite a teacher or student, add students from a CSV, and reset passwords. A generated
          password is shown once and is not stored.
        </p>
      </div>

      {error && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {revealed.length > 0 && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <p className="font-medium">Copy these passwords now. They will not be shown again.</p>
          <ul className="mt-2 space-y-1">
            {revealed.map((item) => (
              <li key={`${item.label}:${item.password}`}>
                {item.label}: <span className="font-mono">{item.password}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {bulkErrors.length > 0 && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <p className="font-medium">Some CSV lines were skipped.</p>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {bulkErrors.map((item) => (
              <li key={`${item.row}:${item.message}`}>
                Row {item.row}: {item.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={handleInvite} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <UserPlus className="h-4 w-4" /> Invite
          </h2>
          <div className="mt-4 space-y-3">
            <label className="block text-sm text-slate-600">
              Name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                required
                className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-slate-900"
              />
            </label>
            <label className="block text-sm text-slate-600">
              Email
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
                className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-slate-900"
              />
            </label>
            <label className="block text-sm text-slate-600">
              Role
              <select
                value={role}
                onChange={(event) => setRole(event.target.value as 'teacher' | 'student')}
                className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-slate-900"
              >
                <option value="teacher">Teacher</option>
                <option value="student">Student</option>
              </select>
            </label>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="mt-4 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            Create account
          </button>
        </form>

        <form onSubmit={handleBulk} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Upload className="h-4 w-4" /> Bulk students
          </h2>
          <p className="mt-2 text-sm text-slate-500">One student per line: name, email, section.</p>
          <textarea
            value={csvText}
            onChange={(event) => setCsvText(event.target.value)}
            rows={6}
            placeholder={'name,email,section\nAda Lovelace,ada@school.edu,Bulk A'}
            className="mt-3 w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-sm text-slate-900"
          />
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <label className="cursor-pointer rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-700">
              Upload CSV
              <input type="file" accept=".csv,text/csv,text/plain" onChange={handleFile} className="hidden" />
            </label>
            <button
              type="submit"
              disabled={busy || !csvText.trim()}
              className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
            >
              Create students
            </button>
          </div>
        </form>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">Name</th>
              <th className="px-4 py-3 font-medium">Email</th>
              <th className="px-4 py-3 font-medium">Role</th>
              <th className="px-4 py-3 font-medium">Section</th>
              <th className="px-4 py-3 font-medium">Active</th>
              <th className="px-4 py-3 font-medium" />
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-slate-500">
                  Loading users…
                </td>
              </tr>
            )}
            {!loading && users.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-slate-500">
                  No users yet.
                </td>
              </tr>
            )}
            {users.map((user) => (
              <tr key={user.id} className="border-t border-slate-100">
                <td className="px-4 py-3 font-medium text-slate-900">{user.name}</td>
                <td className="px-4 py-3 text-slate-600">{user.email}</td>
                <td className="px-4 py-3 capitalize text-slate-600">{user.role}</td>
                <td className="px-4 py-3 text-slate-600">{user.section_name || '—'}</td>
                <td className="px-4 py-3 text-slate-600">{user.is_active ? 'Yes' : 'No'}</td>
                <td className="px-4 py-3 text-right">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleReset(user)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-slate-700 disabled:opacity-60"
                  >
                    <KeyRound className="h-3.5 w-3.5" /> Reset
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
