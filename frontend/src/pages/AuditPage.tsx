import React, { useEffect, useState } from 'react';
import { History } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { AuditLog } from '../types';

export function AuditPage() {
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [entityType, setEntityType] = useState('');
  const [error, setError] = useState<string | null>(null);

  async function load(filter = entityType) {
    try {
      setLogs(await api.getAuditLogs(filter || undefined));
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load audit log.');
    }
  }

  useEffect(() => {
    void load();
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Audit Log</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Successful catalog, settings, schedule, and session changes, newest first.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}

      <div className="flex items-center gap-3">
        <label className="text-xs font-semibold text-slate-600 dark:text-slate-300">Entity type</label>
        <select
          value={entityType}
          onChange={(event) => {
            setEntityType(event.target.value);
            void load(event.target.value);
          }}
          className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">All</option>
          <option value="room">Rooms</option>
          <option value="course">Courses</option>
          <option value="teacher">Teachers</option>
          <option value="section">Sections</option>
          <option value="settings">Settings</option>
          <option value="time_slot">Time slots</option>
          <option value="schedule">Schedules</option>
          <option value="session">Sessions</option>
        </select>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white dark:border-slate-800 dark:bg-slate-900">
        {logs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">No audit entries.</div>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {logs.map((item) => (
              <article key={item.id} className="flex gap-3 px-4 py-3">
                <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-300">
                  <History className="h-4 w-4" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-2 text-sm">
                    <strong className="text-slate-900 dark:text-white">{item.actor_name}</strong>
                    <span className="text-slate-600 dark:text-slate-300">{item.action}</span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                      {item.entity_type} #{item.entity_id}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{item.summary}</p>
                  <time className="mt-1 block text-[11px] text-slate-400">
                    {new Date(item.created_at).toLocaleString()}
                  </time>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
