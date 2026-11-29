import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronRight,
  Globe,
  Play,
  Sparkles,
} from 'lucide-react';
import { TimetableGrid } from '../components/TimetableGrid';
import { api, ApiError } from '../lib/api';
import type {
  DashboardSummary,
  DiagnosticIssue,
  NavPage,
  Room,
  ScheduleDetail,
  ScheduledSession,
  ScheduleSummary,
} from '../types';

export function GeneratePage({
  dashboard,
  onNavigate,
  onGenerated,
}: {
  dashboard: DashboardSummary | null;
  onNavigate: (page: NavPage) => void;
  onGenerated?: () => void;
}) {
  const [academicYear, setAcademicYear] = useState(dashboard?.academic_year || 2025);
  const [semester, setSemester] = useState(dashboard?.semester || 2);
  const [name, setName] = useState('');
  const [autoCombine, setAutoCombine] = useState(true);
  const [publishNow, setPublishNow] = useState(true);
  const [lockFromId, setLockFromId] = useState<string>('');

  const [savedSchedules, setSavedSchedules] = useState<ScheduleSummary[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [issues, setIssues] = useState<DiagnosticIssue[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [result, setResult] = useState<ScheduleDetail | null>(null);
  const [solverMeta, setSolverMeta] = useState<{ status: string; ms: number } | null>(null);

  useEffect(() => {
    async function loadMeta() {
      try {
        const [scheds, rRes, cfg] = await Promise.all([
          api.getSchedules(),
          api.getRooms(),
          api.getSettings(),
        ]);
        setSavedSchedules(scheds);
        setRooms(rRes.rooms);
        setAcademicYear(cfg.academic_year);
        setSemester(cfg.semester);
        setAutoCombine(cfg.auto_combine_sections);
      } catch {
        // handled on action
      }
    }
    void loadMeta();
  }, []);

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    setError(null);
    setIssues([]);
    setWarnings([]);
    setResult(null);
    try {
      const res = await api.generateSchedule({
        academic_year: Number(academicYear),
        semester: Number(semester),
        name: name.trim() || undefined,
        auto_combine_sections: autoCombine,
        publish: publishNow,
        lock_from_schedule_id: lockFromId ? Number(lockFromId) : null,
      });
      setSolverMeta({ status: res.solver_status, ms: res.solver_time_ms });
      setWarnings(res.warnings || []);
      if (!res.success) {
        setIssues(res.issues || []);
      } else if (res.schedule) {
        setResult(res.schedule);
        onGenerated?.();
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to run optimizer.');
    } finally {
      setRunning(false);
    }
  }

  function handleSessionUpdated(updated: ScheduledSession) {
    if (!result) return;
    setResult({
      ...result,
      sessions: result.sessions.map((s) => (s.id === updated.id ? updated : s)),
    });
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="no-print">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Generate Clash-Free Timetable
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Confirm inputs below and run the OR-Tools CP-SAT optimizer to build conflict-free schedules.
        </p>
      </div>

      {/* First-Time Setup Guided Bar */}
      <div className="no-print rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          First-Time Setup Flow
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {[
            { label: '1. Upload / Review Excel', page: 'courses' as NavPage },
            { label: '2. Confirm Rooms', page: 'rooms' as NavPage },
            { label: '3. Confirm Teachers', page: 'teachers' as NavPage },
            { label: '4. Set Sections', page: 'sections' as NavPage },
          ].map((step) => (
            <React.Fragment key={step.page}>
              <button
                type="button"
                onClick={() => onNavigate(step.page)}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 font-semibold text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                <span>{step.label}</span>
              </button>
              <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
            </React.Fragment>
          ))}
          <span className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-1.5 font-semibold text-white">
            <Sparkles className="h-3.5 w-3.5" />
            <span>5. Generate</span>
          </span>
        </div>
      </div>

      {/* Generator Controls */}
      <form
        onSubmit={handleGenerate}
        className="no-print rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
              Academic Year
            </label>
            <input
              type="number"
              min={2000}
              max={2100}
              value={academicYear}
              onChange={(e) => setAcademicYear(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
              Semester
            </label>
            <select
              value={semester}
              onChange={(e) => setSemester(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value={1}>Semester 1</option>
              <option value={2}>Semester 2</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
              Schedule Name (optional)
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={`${academicYear}/${academicYear + 1} Semester ${semester}`}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
              Keep Locked Slots From
            </label>
            <select
              value={lockFromId}
              onChange={(e) => setLockFromId(e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="">Fresh generation (no locks)</option>
              {savedSchedules.map((s) => (
                <option key={s.id} value={String(s.id)}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4 dark:border-slate-800">
          <div className="flex flex-wrap gap-5 text-xs font-medium text-slate-700 dark:text-slate-300">
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={autoCombine}
                onChange={(e) => setAutoCombine(e.target.checked)}
              />
              <span>Auto-combine sections when room capacity allows</span>
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={publishNow}
                onChange={(e) => setPublishNow(e.target.checked)}
              />
              <span>Publish to Student/Staff portal if valid</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={running}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-6 py-2.5 text-sm font-semibold text-white shadow-md shadow-indigo-500/20 transition hover:from-indigo-500 hover:to-violet-500 disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            <span>{running ? 'Optimizing with CP-SAT...' : 'Generate Schedule'}</span>
          </button>
        </div>
      </form>

      {error && (
        <div className="no-print rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}

      {/* Infeasibility Diagnostics */}
      {issues.length > 0 && (
        <div className="no-print space-y-3 rounded-2xl border border-rose-200 bg-rose-50/70 p-5 dark:border-rose-900/60 dark:bg-rose-950/30">
          <div className="flex items-center gap-2 text-sm font-bold text-rose-800 dark:text-rose-300">
            <AlertCircle className="h-5 w-5" />
            <span>
              No Valid Schedule Found ({solverMeta?.status} • {solverMeta?.ms} ms)
            </span>
          </div>
          <div className="space-y-2.5">
            {issues.map((iss, idx) => (
              <div
                key={idx}
                className="rounded-xl border border-rose-200/80 bg-white p-3.5 text-xs dark:border-rose-900/50 dark:bg-slate-900"
              >
                <div className="font-semibold text-rose-700 dark:text-rose-300">{iss.message}</div>
                <div className="mt-1 text-slate-600 dark:text-slate-400">
                  <strong>What to change:</strong> {iss.suggestion}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Success Banner + Interactive Printable Timetable */}
      {result && (
        <>
          <div className="no-print flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50/80 px-4 py-3 text-xs text-emerald-900 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-200">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              <span>
                <strong>Clash-free schedule generated!</strong> Placed {result.sessions.length} weekly sessions (
                {solverMeta?.status} in {solverMeta?.ms} ms).
              </span>
            </div>
            {result.status !== 'published' && (
              <button
                type="button"
                onClick={async () => {
                  await api.publishSchedule(result.id);
                  setResult({ ...result, status: 'published' });
                  onGenerated?.();
                }}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-500"
              >
                <Globe className="h-3.5 w-3.5" />
                <span>Publish to Portal</span>
              </button>
            )}
          </div>

          <TimetableGrid
            scheduleId={result.id}
            title={result.name}
            academicYear={result.academic_year}
            semester={result.semester}
            workingDays={result.working_days}
            lunchWindow={result.lunch_window}
            timeSlots={result.time_slots}
            sessions={result.sessions}
            rooms={rooms}
            editable
            onSessionUpdated={handleSessionUpdated}
          />
        </>
      )}
    </div>
  );
}
