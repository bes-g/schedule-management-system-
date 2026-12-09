import React, { useEffect, useState } from 'react';
import { Clock, KeyRound, Plus, RotateCcw, Save, Settings as SettingsIcon, Trash2 } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { EctsRule, SemesterRecord, SystemSettings, TimeSlotSummary } from '../types';

const ALL_DAYS = [
  { id: 'mon', label: 'Monday' },
  { id: 'tue', label: 'Tuesday' },
  { id: 'wed', label: 'Wednesday' },
  { id: 'thu', label: 'Thursday' },
  { id: 'fri', label: 'Friday' },
  { id: 'sat', label: 'Saturday' },
  { id: 'sun', label: 'Sunday' },
];

export function SettingsPage({
  onOpenChangePassword,
  onDataChanged,
}: {
  onOpenChangePassword: () => void;
  onDataChanged?: () => void;
}) {
  const [cfg, setCfg] = useState<SystemSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [semesters, setSemesters] = useState<SemesterRecord[]>([]);
  const [semName, setSemName] = useState('');
  const [semYear, setSemYear] = useState(2025);
  const [semTerm, setSemTerm] = useState(2);
  const [semStart, setSemStart] = useState('');
  const [semEnd, setSemEnd] = useState('');

  // New slot form
  const [slotCode, setSlotCode] = useState('');
  const [slotLabel, setSlotLabel] = useState('');
  const [slotHalf, setSlotHalf] = useState<'morning' | 'afternoon'>('morning');
  const [slotStart, setSlotStart] = useState('08:00');
  const [slotEnd, setSlotEnd] = useState('10:00');
  const [slotExtended, setSlotExtended] = useState(false);

  // Add ECTS rule
  const [newEctsKey, setNewEctsKey] = useState('4');
  const [newEctsHours, setNewEctsHours] = useState(3.0);
  const [newEctsBlocks, setNewEctsBlocks] = useState('short, short');

  async function load() {
    setLoading(true);
    try {
      const [res, semesterRows] = await Promise.all([api.getSettings(), api.getSemesters()]);
      setCfg(res);
      setSemesters(semesterRows);
      setSemYear(res.academic_year);
      setSemTerm(res.semester);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load settings.');
    } finally {
      setLoading(false);
    }
  }

  async function handleCreateSemester(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await api.createSemester({
        name: semName.trim(),
        academic_year: semYear,
        term: semTerm,
        start_date: semStart || null,
        end_date: semEnd || null,
      });
      setSemName('');
      setSemStart('');
      setSemEnd('');
      setNotice('Semester created. Activate it when this term should be the current one.');
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not create the semester.');
    }
  }

  async function handleActivateSemester(id: number) {
    setError(null);
    setNotice(null);
    try {
      const active = await api.activateSemester(id);
      setNotice(`${active.name} is now the active semester.`);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not activate the semester.');
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleSaveGeneral() {
    if (!cfg) return;
    setError(null);
    setNotice(null);
    try {
      const updated = await api.updateGeneralSettings({
        working_days: cfg.working_days,
        lunch_window: cfg.lunch_window,
        academic_year: cfg.academic_year,
        semester: cfg.semester,
        auto_combine_sections: cfg.auto_combine_sections,
        setup_completed: cfg.setup_completed,
      });
      setCfg(updated);
      setNotice('General working days and term settings saved.');
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save general settings.');
    }
  }

  async function handleSaveEcts() {
    if (!cfg) return;
    setError(null);
    setNotice(null);
    try {
      const updated = await api.updateEctsMapping(cfg.ects_mapping);
      setCfg(updated);
      setNotice('ECTS-to-hours mapping saved.');
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save ECTS mapping.');
    }
  }

  async function handleAddSlot(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await api.createTimeSlot({
        code: slotCode,
        label: slotLabel || `${slotStart} - ${slotEnd}`,
        half_day: slotHalf,
        start_time: slotStart,
        end_time: slotEnd,
        is_extended_exception: slotExtended,
      });
      setSlotCode('');
      setSlotLabel('');
      setNotice('Time slot created.');
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Invalid slot duration or settings.');
    }
  }

  async function handleUpdateSlot(slot: TimeSlotSummary, patch: Partial<TimeSlotSummary>) {
    setError(null);
    try {
      await api.updateTimeSlot(slot.id, patch);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update slot.');
    }
  }

  async function handleDeleteSlot(slot: TimeSlotSummary) {
    if (!confirm(`Delete slot '${slot.code}'?`)) return;
    setError(null);
    try {
      await api.deleteTimeSlot(slot.id);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not delete slot.');
    }
  }

  async function handleResetDefaults() {
    if (!confirm('Reset time slots, working days, lunch window, and ECTS mapping to defaults?')) return;
    setError(null);
    try {
      const updated = await api.resetSettingsDefaults();
      setCfg(updated);
      setNotice('Restored default time slots and ECTS mapping.');
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Reset failed.');
    }
  }

  function addEctsRule() {
    if (!cfg || !newEctsKey.trim()) return;
    const blocks = newEctsBlocks
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    const updatedMap: Record<string, EctsRule> = {
      ...cfg.ects_mapping,
      [newEctsKey.trim()]: { weekly_hours: Number(newEctsHours), blocks },
    };
    setCfg({ ...cfg, ects_mapping: updatedMap });
  }

  if (loading || !cfg) {
    return <div className="p-8 text-center text-sm text-slate-500">Loading settings...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Time Slots, ECTS Rules & Security
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Configure working days, lunch window, normal 1.5h–3h slots, explicit 4h block exceptions, and ECTS hours.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={onOpenChangePassword}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <KeyRound className="h-3.5 w-3.5 text-amber-500" />
            <span>Change Admin Password</span>
          </button>
          <button
            type="button"
            onClick={handleResetDefaults}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <RotateCcw className="h-3.5 w-3.5 text-indigo-500" />
            <span>Reset Defaults</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300">
          {notice}
        </div>
      )}

      {/* General & Working Days */}
      <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3 dark:border-slate-800">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <SettingsIcon className="h-4 w-4 text-indigo-500" />
            <span>Academic Term, Working Days & Lunch Window</span>
          </h2>
          <button
            type="button"
            onClick={handleSaveGeneral}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            <Save className="h-3.5 w-3.5" />
            <span>Save General</span>
          </button>
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
              Academic Year
            </label>
            <input
              type="number"
              value={cfg.academic_year}
              onChange={(e) => setCfg({ ...cfg, academic_year: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
              Default Semester
            </label>
            <select
              value={cfg.semester}
              onChange={(e) => setCfg({ ...cfg, semester: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value={1}>Semester 1</option>
              <option value={2}>Semester 2</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
              Lunch Start
            </label>
            <input
              type="text"
              value={cfg.lunch_window.start}
              onChange={(e) =>
                setCfg({ ...cfg, lunch_window: { ...cfg.lunch_window, start: e.target.value } })
              }
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
              Lunch End
            </label>
            <input
              type="text"
              value={cfg.lunch_window.end}
              onChange={(e) =>
                setCfg({ ...cfg, lunch_window: { ...cfg.lunch_window, end: e.target.value } })
              }
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap gap-2">
            {ALL_DAYS.map((d) => {
              const active = cfg.working_days.includes(d.id);
              return (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => {
                    const next = active
                      ? cfg.working_days.filter((x) => x !== d.id)
                      : [...cfg.working_days, d.id];
                    setCfg({ ...cfg, working_days: next });
                  }}
                  className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                    active
                      ? 'border-indigo-600 bg-indigo-600 text-white'
                      : 'border-slate-200 bg-white text-slate-600 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300'
                  }`}
                >
                  {d.label}
                </button>
              );
            })}
          </div>

          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={cfg.auto_combine_sections}
              onChange={(e) => setCfg({ ...cfg, auto_combine_sections: e.target.checked })}
            />
            <span>Auto-combine compatible sections when room capacity allows</span>
          </label>
        </div>

        <form onSubmit={handleCreateSemester} className="mt-5 border-t border-slate-100 pt-4 dark:border-slate-800">
          <h3 className="text-xs font-semibold text-slate-900 dark:text-white">Semesters</h3>
          <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
            Activating a semester sets the academic year and term above. Courses and schedules stay in place.
          </p>
          <div className="mt-3 grid gap-3 sm:grid-cols-5">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">Name</label>
              <input
                value={semName}
                onChange={(e) => setSemName(e.target.value)}
                required
                placeholder="2018 E.C. Semester 2"
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">Year</label>
              <input
                type="number"
                min={2000}
                max={2100}
                value={semYear}
                onChange={(e) => setSemYear(Number(e.target.value))}
                required
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">Term</label>
              <select
                value={semTerm}
                onChange={(e) => setSemTerm(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value={1}>Semester 1</option>
                <option value={2}>Semester 2</option>
              </select>
            </div>
            <div className="flex items-end">
              <button
                type="submit"
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add semester</span>
              </button>
            </div>
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                Start date (optional)
              </label>
              <input
                type="date"
                value={semStart}
                onChange={(e) => setSemStart(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                End date (optional)
              </label>
              <input
                type="date"
                value={semEnd}
                onChange={(e) => setSemEnd(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>
          <ul className="mt-4 space-y-2">
            {semesters.map((semester) => (
              <li
                key={semester.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-700"
              >
                <div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-white">{semester.name}</p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">
                    {semester.academic_year}/{semester.academic_year + 1} · Semester {semester.term}
                    {semester.start_date || semester.end_date
                      ? ` · ${semester.start_date || '…'} to ${semester.end_date || '…'}`
                      : ''}
                  </p>
                </div>
                {semester.is_active ? (
                  <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-[11px] font-semibold text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300">
                    Active
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => void handleActivateSemester(semester.id)}
                    className="rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100 dark:border-indigo-500/30 dark:bg-indigo-500/15 dark:text-indigo-300"
                  >
                    Set active
                  </button>
                )}
              </li>
            ))}
          </ul>
        </form>
      </section>

      {/* Time Slots Editor */}
      <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <div className="border-b border-slate-100 pb-3 dark:border-slate-800">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <Clock className="h-4 w-4 text-teal-500" />
            <span>Class Time Slots (Normal 1.5h–3h & 4h Extended Exceptions)</span>
          </h2>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <tr>
                <th className="px-3 py-2">Code</th>
                <th className="px-3 py-2">Label</th>
                <th className="px-3 py-2">Half-Day</th>
                <th className="px-3 py-2">Start</th>
                <th className="px-3 py-2">End</th>
                <th className="px-3 py-2">Duration</th>
                <th className="px-3 py-2">4h Exception</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2 text-right">Delete</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {cfg.time_slots.map((s) => (
                <tr key={s.id}>
                  <td className="px-3 py-2 font-bold">{s.code}</td>
                  <td className="px-3 py-2">
                    <input
                      type="text"
                      defaultValue={s.label}
                      onBlur={(e) => {
                        if (e.target.value !== s.label) void handleUpdateSlot(s, { label: e.target.value });
                      }}
                      className="w-44 rounded-lg border border-slate-200 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-950"
                    />
                  </td>
                  <td className="px-3 py-2 capitalize">{s.half_day}</td>
                  <td className="px-3 py-2">
                    <input
                      type="text"
                      defaultValue={s.start_time}
                      onBlur={(e) => {
                        if (e.target.value !== s.start_time)
                          void handleUpdateSlot(s, { start_time: e.target.value });
                      }}
                      className="w-16 rounded-lg border border-slate-200 bg-white px-2 py-1 tabular-nums dark:border-slate-700 dark:bg-slate-950"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="text"
                      defaultValue={s.end_time}
                      onBlur={(e) => {
                        if (e.target.value !== s.end_time) void handleUpdateSlot(s, { end_time: e.target.value });
                      }}
                      className="w-16 rounded-lg border border-slate-200 bg-white px-2 py-1 tabular-nums dark:border-slate-700 dark:bg-slate-950"
                    />
                  </td>
                  <td className="px-3 py-2 font-semibold tabular-nums">
                    {(s.duration_minutes / 60).toFixed(2).replace(/\.00$/, '')}h ({s.duration_minutes}m)
                  </td>
                  <td className="px-3 py-2">
                    <button
                      type="button"
                      onClick={() =>
                        void handleUpdateSlot(s, { is_extended_exception: !s.is_extended_exception })
                      }
                      className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                        s.is_extended_exception
                          ? 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300'
                          : 'bg-slate-100 text-slate-500 dark:bg-slate-800'
                      }`}
                    >
                      {s.is_extended_exception ? '4h Exception' : 'Normal'}
                    </button>
                  </td>
                  <td className="px-3 py-2">
                    <button
                      type="button"
                      onClick={() => void handleUpdateSlot(s, { is_active: !s.is_active })}
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        s.is_active
                          ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                          : 'bg-slate-200 text-slate-500 dark:bg-slate-800'
                      }`}
                    >
                      {s.is_active ? 'Active' : 'Off'}
                    </button>
                  </td>
                  <td className="px-3 py-2 text-right">
                    <button
                      type="button"
                      onClick={() => void handleDeleteSlot(s)}
                      className="rounded-lg p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/30"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Add Custom Slot */}
        <form onSubmit={handleAddSlot} className="mt-4 grid gap-2.5 border-t border-slate-100 pt-4 text-xs sm:grid-cols-7 dark:border-slate-800">
          <input
            type="text"
            required
            value={slotCode}
            onChange={(e) => setSlotCode(e.target.value)}
            placeholder="Code (e.g. M3)"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="text"
            value={slotLabel}
            onChange={(e) => setSlotLabel(e.target.value)}
            placeholder="Label (optional)"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 sm:col-span-2 dark:border-slate-700 dark:bg-slate-950"
          />
          <select
            value={slotHalf}
            onChange={(e) => setSlotHalf(e.target.value as 'morning' | 'afternoon')}
            className="rounded-xl border border-slate-300 bg-white px-2.5 py-2 dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="morning">Morning</option>
            <option value="afternoon">Afternoon</option>
          </select>
          <input
            type="text"
            required
            value={slotStart}
            onChange={(e) => setSlotStart(e.target.value)}
            placeholder="08:00"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="text"
            required
            value={slotEnd}
            onChange={(e) => setSlotEnd(e.target.value)}
            placeholder="10:00"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
          />
          <div className="flex items-center gap-2">
            <label className="inline-flex items-center gap-1 text-[11px]">
              <input
                type="checkbox"
                checked={slotExtended}
                onChange={(e) => setSlotExtended(e.target.checked)}
              />
              <span>4h</span>
            </label>
            <button
              type="submit"
              className="flex-1 rounded-xl bg-teal-600 px-3 py-2 font-semibold text-white hover:bg-teal-500"
            >
              + Slot
            </button>
          </div>
        </form>
      </section>

      {/* ECTS-to-Hours Mapping */}
      <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3 dark:border-slate-800">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              ECTS-to-Weekly-Hours Mapping
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Valid block tokens: <code className="rounded bg-slate-100 px-1 dark:bg-slate-800">short</code> (1.5h–2h),{' '}
              <code className="rounded bg-slate-100 px-1 dark:bg-slate-800">long</code> (2.33h–3h),{' '}
              <code className="rounded bg-slate-100 px-1 dark:bg-slate-800">extended</code> (4h exception).
            </p>
          </div>
          <button
            type="button"
            onClick={handleSaveEcts}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            <Save className="h-3.5 w-3.5" />
            <span>Save ECTS Rules</span>
          </button>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(cfg.ects_mapping)
            .sort(([a], [b]) => Number(a) - Number(b))
            .map(([ectsKey, rule]) => (
              <div
                key={ectsKey}
                className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-950/60"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-slate-900 dark:text-white">{ectsKey} ECTS</span>
                  <button
                    type="button"
                    onClick={() => {
                      const copy = { ...cfg.ects_mapping };
                      delete copy[ectsKey];
                      setCfg({ ...cfg, ects_mapping: copy });
                    }}
                    className="text-slate-400 hover:text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[10px] text-slate-500">Weekly Hours</label>
                    <input
                      type="number"
                      step={0.1}
                      value={rule.weekly_hours}
                      onChange={(e) =>
                        setCfg({
                          ...cfg,
                          ects_mapping: {
                            ...cfg.ects_mapping,
                            [ectsKey]: { ...rule, weekly_hours: Number(e.target.value) },
                          },
                        })
                      }
                      className="mt-0.5 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 tabular-nums dark:border-slate-700 dark:bg-slate-900"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-slate-500">Blocks (comma sep.)</label>
                    <input
                      type="text"
                      value={rule.blocks.join(', ')}
                      onChange={(e) =>
                        setCfg({
                          ...cfg,
                          ects_mapping: {
                            ...cfg.ects_mapping,
                            [ectsKey]: {
                              ...rule,
                              blocks: e.target.value
                                .split(',')
                                .map((s) => s.trim())
                                .filter(Boolean),
                            },
                          },
                        })
                      }
                      className="mt-0.5 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                    />
                  </div>
                </div>
              </div>
            ))}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 text-xs dark:border-slate-800">
          <input
            type="number"
            min={1}
            value={newEctsKey}
            onChange={(e) => setNewEctsKey(e.target.value)}
            placeholder="ECTS"
            className="w-20 rounded-xl border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="number"
            step={0.1}
            value={newEctsHours}
            onChange={(e) => setNewEctsHours(Number(e.target.value))}
            placeholder="Hours"
            className="w-24 rounded-xl border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="text"
            value={newEctsBlocks}
            onChange={(e) => setNewEctsBlocks(e.target.value)}
            placeholder="Blocks e.g. long, short"
            className="w-48 rounded-xl border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-950"
          />
          <button
            type="button"
            onClick={addEctsRule}
            className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Add ECTS Row</span>
          </button>
        </div>
      </section>
    </div>
  );
}
