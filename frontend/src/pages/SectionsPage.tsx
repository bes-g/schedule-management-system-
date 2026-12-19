import React, { useEffect, useState } from 'react';
import { AlertTriangle, GraduationCap, Link2, Plus, Sparkles, Trash2 } from 'lucide-react';
import { SpreadsheetActions } from '../components/SpreadsheetActions';
import { api, ApiError } from '../lib/api';
import type { Course, NavPage, Section } from '../types';

export function SectionsPage({
  onNavigate,
  onDataChanged,
}: {
  onNavigate: (page: NavPage) => void;
  onDataChanged?: () => void;
}) {
  const [sections, setSections] = useState<Section[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [staleCount, setStaleCount] = useState(0);

  // Add section form
  const [newYear, setNewYear] = useState(2);
  const [newName, setNewName] = useState('');
  const [newStream, setNewStream] = useState('');
  const [newCount, setNewCount] = useState(30);

  // Explicit combine helper
  const [combineCourseId, setCombineCourseId] = useState<number>(0);
  const [combineSecIds, setCombineSecIds] = useState<Set<number>>(new Set());
  const [combineLabel, setCombineLabel] = useState('A');

  async function load() {
    setLoading(true);
    try {
      const [sData, cData] = await Promise.all([api.getSections(), api.getCourses()]);
      setSections(sData);
      setCourses(cData);
      if (!combineCourseId && cData.length > 0) {
        const firstSched = cData.find((c) => c.required_room_type !== 'none');
        if (firstSched) setCombineCourseId(firstSched.id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load sections.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleAddSection(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await api.createSection({
        year: Number(newYear),
        name: newName,
        stream: newStream.trim() || null,
        student_count: Number(newCount),
      });
      setNewName('');
      setNewStream('');
      setStaleCount(res.stale_schedules_count);
      setNotice(`Added section '${res.section.name}' to Year ${res.section.year}.`);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not add section.');
    }
  }

  async function handleUpdateSection(sec: Section, patch: Partial<Section>) {
    setError(null);
    try {
      const res = await api.updateSection(sec.id, patch);
      setStaleCount(res.stale_schedules_count);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update section.');
    }
  }

  async function handleDeleteSection(sec: Section) {
    if (!confirm(`Delete Year ${sec.year} Section '${sec.name}'? Saved schedules will stay intact.`)) return;
    setError(null);
    try {
      const res = await api.deleteSection(sec.id);
      setStaleCount(res.stale_schedules_count);
      setNotice(res.message);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not delete section.');
    }
  }

  async function handleApplyCombine(clear = false) {
    if (!combineCourseId || combineSecIds.size === 0) return;
    setError(null);
    try {
      const res = await api.setCombineGroup({
        course_id: combineCourseId,
        section_ids: Array.from(combineSecIds),
        combine_group: clear ? null : combineLabel || 'A',
      });
      setStaleCount(res.stale_schedules_count);
      setNotice(clear ? 'Cleared explicit combine group.' : 'Saved combined-section link.');
      setCombineSecIds(new Set());
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to update combine group.');
    }
  }

  const years = Array.from(new Set([...[1, 2, 3, 4, 5], ...sections.map((s) => s.year)])).sort(
    (a, b) => a - b
  );
  const selectedCombineCourse = courses.find((c) => c.id === combineCourseId) || null;
  const combineEligibleSections = selectedCombineCourse
    ? sections.filter(
        (s) =>
          s.year === selectedCombineCourse.year &&
          (!selectedCombineCourse.elective_stream || s.stream === selectedCombineCourse.elective_stream)
      )
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Sections, Student Counts & Streams
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Add or remove sections per year, adjust student counts, and configure combined classes.
        </p>
      </div>

      <SpreadsheetActions resource="sections" onImported={() => { void load(); onDataChanged?.(); }} />

      {staleCount > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
            <span>
              <strong>{staleCount} saved schedule(s)</strong> were marked as needing regeneration (existing snapshots remain safe and viewable).
            </span>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('generate')}
            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-600 px-3 py-1.5 font-semibold text-white hover:bg-amber-500"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>Regenerate Schedule</span>
          </button>
        </div>
      )}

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

      {/* Add Section Form */}
      <form
        onSubmit={handleAddSection}
        className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900"
      >
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
          <GraduationCap className="h-4 w-4 text-indigo-500" />
          <span>Add Section or Stream</span>
        </h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-5">
          <select
            value={newYear}
            onChange={(e) => setNewYear(Number(e.target.value))}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            {[1, 2, 3, 4, 5, 6].map((y) => (
              <option key={y} value={y}>
                Year {y}
              </option>
            ))}
          </select>
          <input
            type="text"
            required
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Name (e.g. 4 or mechatronics)"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="text"
            value={newStream}
            onChange={(e) => setNewStream(e.target.value)}
            placeholder="Stream tag (optional)"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="number"
            min={0}
            max={500}
            required
            value={newCount}
            onChange={(e) => setNewCount(Number(e.target.value))}
            placeholder="Students"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-950"
          />
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500"
          >
            <Plus className="h-4 w-4" />
            <span>Add Section</span>
          </button>
        </div>
      </form>

      {/* Sections Grouped by Year */}
      {loading ? (
        <div className="p-8 text-center text-sm text-slate-500">Loading sections...</div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {years.map((yr) => {
            const yrSections = sections.filter((s) => s.year === yr);
            const totalStudents = yrSections.filter((s) => s.is_active).reduce((acc, s) => acc + s.student_count, 0);
            return (
              <div
                key={yr}
                className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="flex items-center justify-between border-b border-slate-100 pb-3 dark:border-slate-800">
                  <div>
                    <h3 className="text-base font-bold text-slate-900 dark:text-white">Year {yr}</h3>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {yrSections.filter((s) => s.is_active).length} active section(s) • {totalStudents} students
                    </p>
                  </div>
                </div>

                <div className="mt-3 space-y-2">
                  {yrSections.length === 0 ? (
                    <div className="text-xs text-slate-400">No sections configured for Year {yr}.</div>
                  ) : (
                    yrSections.map((sec) => (
                      <div
                        key={sec.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200/70 bg-slate-50/70 px-3 py-2 dark:border-slate-800 dark:bg-slate-950/50"
                      >
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold capitalize text-slate-900 dark:text-white">
                            {sec.stream ? sec.name : `Section ${sec.name}`}
                          </span>
                          {sec.stream && (
                            <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold capitalize text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">
                              stream: {sec.stream}
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          <label className="text-[11px] text-slate-500">Students:</label>
                          <input
                            type="number"
                            min={0}
                            max={500}
                            defaultValue={sec.student_count}
                            onBlur={(e) => {
                              const val = Number(e.target.value);
                              if (!Number.isNaN(val) && val !== sec.student_count) {
                                void handleUpdateSection(sec, { student_count: val });
                              }
                            }}
                            className="w-16 rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs font-semibold tabular-nums dark:border-slate-700 dark:bg-slate-900"
                          />
                          <button
                            type="button"
                            onClick={() => void handleUpdateSection(sec, { is_active: !sec.is_active })}
                            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                              sec.is_active
                                ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                                : 'bg-slate-200 text-slate-500 dark:bg-slate-800'
                            }`}
                          >
                            {sec.is_active ? 'Active' : 'Off'}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDeleteSection(sec)}
                            className="rounded-lg p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/30"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Explicit Section Combining Panel */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
          <Link2 className="h-4 w-4 text-teal-500" />
          <span>Explicit Section Combining (Optional)</span>
        </h2>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          When Auto-Combine is enabled in Settings, sections with the same teacher are automatically combined whenever room capacity allows. Use this panel to force or group specific sections for a course.
        </p>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <select
            value={combineCourseId}
            onChange={(e) => {
              setCombineCourseId(Number(e.target.value));
              setCombineSecIds(new Set());
            }}
            className="min-w-[260px] rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium dark:border-slate-700 dark:bg-slate-950"
          >
            {courses
              .filter((c) => c.required_room_type !== 'none')
              .map((c) => (
                <option key={c.id} value={c.id}>
                  Y{c.year} S{c.semester} • {c.code} — {c.title}
                </option>
              ))}
          </select>

          <input
            type="text"
            value={combineLabel}
            onChange={(e) => setCombineLabel(e.target.value)}
            placeholder="Group key (e.g. A)"
            className="w-28 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          />

          <div className="flex flex-wrap gap-1.5">
            {combineEligibleSections.map((sec) => {
              const selected = combineSecIds.has(sec.id);
              const existingGrp = selectedCombineCourse?.assignments.find(
                (a) => a.section_id === sec.id
              )?.combine_group;
              return (
                <button
                  key={sec.id}
                  type="button"
                  onClick={() => {
                    const next = new Set(combineSecIds);
                    if (next.has(sec.id)) next.delete(sec.id);
                    else next.add(sec.id);
                    setCombineSecIds(next);
                  }}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                    selected
                      ? 'border-teal-600 bg-teal-600 text-white'
                      : 'border-slate-300 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300'
                  }`}
                >
                  {sec.name} ({sec.student_count}) {existingGrp ? `[${existingGrp}]` : ''}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            disabled={combineSecIds.size < 1}
            onClick={() => void handleApplyCombine(false)}
            className="rounded-xl bg-teal-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-teal-500 disabled:opacity-50"
          >
            Combine Selected
          </button>
          <button
            type="button"
            disabled={combineSecIds.size < 1}
            onClick={() => void handleApplyCombine(true)}
            className="rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-300"
          >
            Unlink
          </button>
        </div>
      </div>
    </div>
  );
}
