import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CalendarCheck2,
  Clock,
  Globe,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { TimetableGrid } from '../components/TimetableGrid';
import { SpreadsheetActions } from '../components/SpreadsheetActions';
import { api, ApiError } from '../lib/api';
import type { NavPage, Room, ScheduleDetail, ScheduledSession, ScheduleSnapshot, ScheduleSummary, Section } from '../types';

export function SchedulesPage({
  onNavigate,
  onDataChanged,
}: {
  onNavigate: (page: NavPage) => void;
  onDataChanged?: () => void;
}) {
  const [schedules, setSchedules] = useState<ScheduleSummary[]>([]);
  const [selected, setSelected] = useState<ScheduleDetail | null>(null);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [snapshots, setSnapshots] = useState<ScheduleSnapshot[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadList() {
    setLoading(true);
    try {
      const [list, rRes, sRes] = await Promise.all([api.getSchedules(), api.getRooms(), api.getSections()]);
      setSchedules(list);
      setRooms(rRes.rooms);
      setSections(sRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load schedules.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadList();
  }, []);

  async function openSchedule(id: number) {
    setError(null);
    try {
      const [detail, snapshotRows] = await Promise.all([
        api.getScheduleDetail(id),
        api.getScheduleSnapshots(id),
      ]);
      setSelected(detail);
      setSnapshots(snapshotRows);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load schedule.');
    }
  }

  async function handlePublish(id: number) {
    setError(null);
    try {
      const res = await api.publishSchedule(id);
      setNotice(res.message);
      await loadList();
      if (selected && selected.id === id) {
        setSelected({ ...selected, status: 'published' });
      }
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Publish failed.');
    }
  }

  async function handleDelete(id: number, name: string) {
    if (!confirm(`Delete saved schedule '${name}'?`)) return;
    setError(null);
    try {
      await api.deleteSchedule(id);
      setNotice(`Deleted '${name}'.`);
      if (selected?.id === id) setSelected(null);
      await loadList();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Delete failed.');
    }
  }

  async function handleRegenerateLocked(base: ScheduleDetail) {
    setError(null);
    setNotice(null);
    try {
      const res = await api.generateSchedule({
        academic_year: base.academic_year,
        semester: base.semester,
        name: `${base.name} (Regenerated)`,
        lock_from_schedule_id: base.id,
        publish: base.status === 'published',
      });
      if (!res.success || !res.schedule) {
        setError(res.issues?.map((i) => i.message).join(' ') || 'Regeneration failed.');
        return;
      }
      setNotice('Generated fresh schedule preserving locked slots.');
      setSelected(res.schedule);
      await loadList();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to regenerate.');
    }
  }

  function handleSessionUpdated(updated: ScheduledSession) {
    if (!selected) return;
    setSelected({
      ...selected,
      sessions: selected.sessions.map((s) => (s.id === updated.id ? updated : s)),
    });
  }

  async function handleRestore(snapshot: ScheduleSnapshot) {
    if (!selected) return;
    if (
      selected.status === 'published'
      && !confirm('Restore this snapshot onto the published schedule?')
    ) return;
    setError(null);
    try {
      const res = await api.restoreScheduleSnapshot(
        selected.id,
        snapshot.id,
        selected.status === 'published',
      );
      setNotice(res.message);
      await openSchedule(selected.id);
      await loadList();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not restore snapshot.');
    }
  }

  if (selected) {
    return (
      <div className="space-y-4">
        <div className="no-print flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>All Saved Schedules</span>
            </button>
            <div>
              <h1 className="text-lg font-bold text-slate-900 dark:text-white">{selected.name}</h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {selected.academic_year}/{selected.academic_year + 1} • Semester {selected.semester} •{' '}
                {selected.sessions.length} sessions • Solver: {selected.solver_status}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleRegenerateLocked(selected)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 dark:border-indigo-500/30 dark:bg-indigo-500/15 dark:text-indigo-300"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Lock & Regenerate Rest</span>
            </button>
            {selected.status !== 'published' ? (
              <button
                type="button"
                onClick={() => void handlePublish(selected.id)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                <Globe className="h-3.5 w-3.5" />
                <span>Publish to Portal</span>
              </button>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-xl bg-emerald-100 px-3 py-1.5 text-xs font-semibold text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300">
                <Globe className="h-3.5 w-3.5" />
                <span>Published</span>
              </span>
            )}
            <button
              type="button"
              onClick={() => void handleDelete(selected.id, selected.name)}
              className="inline-flex items-center gap-1 rounded-xl border border-rose-200 px-3 py-1.5 text-xs font-semibold text-rose-600 hover:bg-rose-50 dark:border-rose-900/50 dark:text-rose-400"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Delete</span>
            </button>
          </div>
        </div>

        <SpreadsheetActions
          resource="schedules"
          scheduleId={selected.id}
          onImported={() => {
            void openSchedule(selected.id);
            void loadList();
            onDataChanged?.();
          }}
        />

        {selected.is_stale && (
          <div className="no-print flex items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200">
            <span className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              <span>{selected.stale_reason || 'Department inputs changed since this schedule was generated.'}</span>
            </span>
            <button
              type="button"
              onClick={() => onNavigate('generate')}
              className="font-semibold underline"
            >
              Regenerate
            </button>
          </div>
        )}

        {error && (
          <div className="no-print rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
            {error}
          </div>
        )}
        {notice && (
          <div className="no-print rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300">
            {notice}
          </div>
        )}

        {snapshots.length > 0 && (
          <div className="no-print rounded-2xl border border-slate-200/80 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-bold text-slate-900 dark:text-white">Snapshots</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">Restore a saved copy of this schedule.</p>
              </div>
            </div>
            <div className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
              {snapshots.map((snapshot) => (
                <div key={snapshot.id} className="flex items-center justify-between gap-3 py-2 text-xs">
                  <div>
                    <strong className="text-slate-800 dark:text-slate-200">{snapshot.label}</strong>
                    {snapshot.created_at && (
                      <span className="ml-2 text-slate-400">{new Date(snapshot.created_at).toLocaleString()}</span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleRestore(snapshot)}
                    className="rounded-lg border border-indigo-200 px-2.5 py-1.5 font-semibold text-indigo-700 hover:bg-indigo-50 dark:border-indigo-500/30 dark:text-indigo-300"
                  >
                    Restore
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        <TimetableGrid
          scheduleId={selected.id}
          title={selected.name}
          academicYear={selected.academic_year}
          semester={selected.semester}
          workingDays={selected.working_days}
          lunchWindow={selected.lunch_window}
          timeSlots={selected.time_slots}
          sessions={selected.sessions}
          rooms={rooms}
          sections={sections}
          editable
          onSessionUpdated={handleSessionUpdated}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Saved & Imported Schedules
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Browse generated timetables and imported reference schedules, print on A4 landscape, download PDF, or publish.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onNavigate('generate')}
          className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          + Generate New Schedule
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300">
          {notice}
        </div>
      )}

      {loading ? (
        <div className="p-8 text-center text-sm text-slate-500">Loading saved schedules...</div>
      ) : schedules.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center dark:border-slate-700 dark:bg-slate-900">
          <CalendarCheck2 className="mx-auto h-10 w-10 text-slate-400" />
          <h3 className="mt-3 text-sm font-semibold text-slate-900 dark:text-white">No saved schedules yet</h3>
          <p className="mt-1 text-xs text-slate-500">Run the optimizer on the Generate page to create your first schedule.</p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {schedules.map((s) => (
            <div
              key={s.id}
              onClick={() => void openSchedule(s.id)}
              className="group cursor-pointer rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card transition hover:border-indigo-300 hover:shadow-elevated dark:border-slate-800 dark:bg-slate-900 dark:hover:border-indigo-500/50"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-bold text-slate-900 group-hover:text-indigo-600 dark:text-white dark:group-hover:text-indigo-400">
                      {s.name}
                    </h3>
                    {s.status === 'published' && (
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300">
                        Published
                      </span>
                    )}
                    {s.is_stale && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800 dark:bg-amber-500/20 dark:text-amber-300">
                        Needs Regeneration
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {s.academic_year}/{s.academic_year + 1} • Semester {s.semester} • {s.session_count} sessions
                  </p>
                </div>

                <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                  {s.status !== 'published' && (
                    <button
                      type="button"
                      onClick={() => void handlePublish(s.id)}
                      title="Publish to Student/Staff Portal"
                      className="rounded-lg p-1.5 text-slate-400 hover:bg-emerald-50 hover:text-emerald-600 dark:hover:bg-emerald-950/30"
                    >
                      <Globe className="h-4 w-4" />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void handleDelete(s.id, s.name)}
                    title="Delete schedule"
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/30"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {s.is_stale && s.stale_reason && (
                <div className="mt-3 rounded-lg bg-amber-50 px-3 py-1.5 text-[11px] text-amber-800 dark:bg-amber-500/10 dark:text-amber-300">
                  {s.stale_reason}
                </div>
              )}

              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-[11px] text-slate-400 dark:border-slate-800">
                <span className="flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  {s.solver_status} ({s.solver_time_ms} ms)
                </span>
                <span className="font-semibold text-indigo-600 dark:text-indigo-400">Open Timetable →</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
