import React, { useEffect, useState } from 'react';
import { Check, Plus, Save, Trash2, Users } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { Course, Section, Teacher, TimeSlotSummary } from '../types';

const DAY_LABELS: Record<string, string> = {
  mon: 'Mon',
  tue: 'Tue',
  wed: 'Wed',
  thu: 'Thu',
  fri: 'Fri',
  sat: 'Sat',
  sun: 'Sun',
};

export function TeachersPage({ onDataChanged }: { onDataChanged?: () => void }) {
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [slots, setSlots] = useState<TimeSlotSummary[]>([]);
  const [workingDays, setWorkingDays] = useState<string[]>(['mon', 'tue', 'wed', 'thu', 'fri']);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // New teacher form
  const [newName, setNewName] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [newMaxHours, setNewMaxHours] = useState(6);

  // Editing state for selected teacher
  const [editName, setEditName] = useState('');
  const [editEmail, setEditEmail] = useState('');
  const [editPassword, setEditPassword] = useState('');
  const [editMaxHours, setEditMaxHours] = useState(6);
  const [editAvail, setEditAvail] = useState<Record<string, string[]>>({});
  const [editPairs, setEditPairs] = useState<Set<string>>(new Set());
  const [assignSemester, setAssignSemester] = useState<number>(2);

  async function load(selectTeacherId?: number) {
    setLoading(true);
    try {
      const [tData, cData, sData, cfg] = await Promise.all([
        api.getTeachers(),
        api.getCourses(),
        api.getSections(),
        api.getSettings(),
      ]);
      setTeachers(tData);
      setCourses(cData);
      setSections(sData);
      setSlots(cfg.time_slots);
      setWorkingDays(cfg.working_days);
      setAssignSemester(cfg.semester);

      const target =
        tData.find((t) => t.id === (selectTeacherId ?? selectedId)) || tData[0] || null;
      if (target) {
        selectTeacher(target);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load teachers.');
    } finally {
      setLoading(false);
    }
  }

  function selectTeacher(t: Teacher) {
    setSelectedId(t.id);
    setEditName(t.name);
    setEditEmail(t.email || '');
    setEditPassword('');
    setEditMaxHours(t.max_hours_per_day);
    setEditAvail(t.availability || {});
    setEditPairs(new Set(t.assignments.map((a) => `${a.course_id}:${a.section_id}`)));
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleAddTeacher(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    const defaultAvail: Record<string, string[]> = {};
    const allCodes = slots.map((s) => s.code);
    for (const d of workingDays) defaultAvail[d] = [...allCodes];
    try {
      const created = await api.createTeacher({
        name: newName,
        email: newEmail || null,
        ...(newPassword ? { password: newPassword } : {}),
        max_hours_per_day: Number(newMaxHours),
        availability: defaultAvail,
      });
      setNewName('');
      setNewEmail('');
      setNewPassword('');
      setNotice(`Added teacher '${created.name}'.`);
      await load(created.id);
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not create teacher.');
    }
  }

  function toggleSlot(day: string, slotCode: string) {
    const current = new Set(editAvail[day] || []);
    if (current.has(slotCode)) current.delete(slotCode);
    else current.add(slotCode);
    setEditAvail({ ...editAvail, [day]: Array.from(current) });
  }

  function toggleDayAll(day: string, enable: boolean) {
    setEditAvail({
      ...editAvail,
      [day]: enable ? slots.map((s) => s.code) : [],
    });
  }

  function togglePair(courseId: number, sectionId: number) {
    const key = `${courseId}:${sectionId}`;
    const next = new Set(editPairs);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setEditPairs(next);
  }

  async function handleSaveSelected() {
    if (!selectedId) return;
    setError(null);
    setNotice(null);
    try {
      await api.updateTeacher(selectedId, {
        name: editName,
        email: editEmail || null,
        ...(editPassword ? { password: editPassword } : {}),
        max_hours_per_day: Number(editMaxHours),
        availability: editAvail,
      });
      setEditPassword('');
      const assignmentsPayload = Array.from(editPairs).map((k) => {
        const [course_id, section_id] = k.split(':').map(Number);
        return { course_id, section_id };
      });
      await api.replaceTeacherAssignments(selectedId, assignmentsPayload);
      setNotice(`Saved settings and ${assignmentsPayload.length} section assignment(s) for ${editName}.`);
      await load(selectedId);
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save teacher.');
    }
  }

  async function handleDelete(t: Teacher) {
    if (!confirm(`Delete teacher '${t.name}'?`)) return;
    setError(null);
    try {
      await api.deleteTeacher(t.id);
      setNotice(`Deleted teacher '${t.name}'.`);
      setSelectedId(null);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not delete teacher.');
    }
  }

  const selectedTeacher = teachers.find((t) => t.id === selectedId) || null;
  const schedulableCourses = courses.filter(
    (c) => c.semester === assignSemester && c.required_room_type !== 'none'
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Teachers & Availability
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Add instructors, configure available days/slots and max hours/day, and assign courses & sections.
        </p>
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

      {/* Quick Add Teacher Form */}
      <form
        onSubmit={handleAddTeacher}
        className="flex flex-wrap items-end gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="min-w-[220px] flex-1">
          <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
            New Teacher Name
          </label>
          <input
            type="text"
            required
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g. Dr. Mekonnen"
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <div className="min-w-[180px]">
          <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
            Teacher Email
          </label>
          <input
            type="email"
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            placeholder="teacher@example.edu"
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <div className="w-40">
          <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
            Portal Password
          </label>
          <input
            type="password"
            minLength={4}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="Optional"
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <div className="w-36">
          <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
            Max Hours / Day
          </label>
          <input
            type="number"
            min={1}
            max={12}
            step={0.5}
            value={newMaxHours}
            onChange={(e) => setNewMaxHours(Number(e.target.value))}
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" />
          <span>Add Teacher</span>
        </button>
      </form>

      {/* Split Master/Detail View */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Directory */}
        <div className="space-y-2 lg:col-span-4">
          {loading ? (
            <div className="rounded-2xl bg-white p-6 text-center text-xs text-slate-500 dark:bg-slate-900">
              Loading teachers...
            </div>
          ) : (
            teachers.map((t) => {
              const active = t.id === selectedId;
              return (
                <div
                  key={t.id}
                  onClick={() => selectTeacher(t)}
                  className={`flex cursor-pointer items-center justify-between rounded-2xl border p-4 transition ${
                    active
                      ? 'border-indigo-500 bg-indigo-50/70 shadow-sm dark:border-indigo-500/60 dark:bg-indigo-500/15'
                      : 'border-slate-200/80 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <Users className="h-4 w-4 shrink-0 text-indigo-500" />
                      <span className="truncate text-sm font-bold text-slate-900 dark:text-white">
                        {t.name}
                      </span>
                      {t.is_preset && (
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500 dark:bg-slate-800 dark:text-slate-400">
                          Preset
                        </span>
                      )}
                    </div>
                    <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      Max {t.max_hours_per_day}h/day • {t.assignments.length} assigned section(s)
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      void handleDelete(t);
                    }}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/30"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              );
            })
          )}
        </div>

        {/* Right Settings Editor */}
        <div className="lg:col-span-8">
          {selectedTeacher ? (
            <div className="space-y-5 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4 dark:border-slate-800">
                <div>
                  <h2 className="text-base font-bold text-slate-900 dark:text-white">
                    {selectedTeacher.name} — Settings & Assignments
                  </h2>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Teachers are strictly protected against double-booking (including combined classes).
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleSaveSelected}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
                >
                  <Save className="h-3.5 w-3.5" />
                  <span>Save Teacher Settings</span>
                </button>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                    Instructor Name
                  </label>
                  <input
                    type="text"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                    Teacher Login Email
                  </label>
                  <input
                    type="email"
                    value={editEmail}
                    onChange={(e) => setEditEmail(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                    Set Portal Password
                  </label>
                  <input
                    type="password"
                    minLength={4}
                    value={editPassword}
                    onChange={(e) => setEditPassword(e.target.value)}
                    placeholder="Leave blank to keep current password"
                    className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                    Max Teaching Hours Per Day
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={12}
                    step={0.5}
                    value={editMaxHours}
                    onChange={(e) => setEditMaxHours(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
              </div>

              {/* Availability Matrix */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Available Days & Time Slots
                </h3>
                <div className="mt-2 overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-slate-600 dark:bg-slate-950/60 dark:text-slate-300">
                      <tr>
                        <th className="px-3 py-2">Day</th>
                        {slots.map((s) => (
                          <th key={s.code} className="px-2 py-2 text-center">
                            <div>{s.code}</div>
                            <div className="text-[10px] font-normal text-slate-400">
                              {s.start_time}-{s.end_time}
                            </div>
                          </th>
                        ))}
                        <th className="px-2 py-2 text-right">Quick</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {workingDays.map((day) => {
                        const dayCodes = editAvail[day] || [];
                        return (
                          <tr key={day}>
                            <td className="px-3 py-2 font-semibold">{DAY_LABELS[day] || day}</td>
                            {slots.map((s) => {
                              const on = dayCodes.includes(s.code);
                              return (
                                <td key={s.code} className="px-2 py-2 text-center">
                                  <button
                                    type="button"
                                    onClick={() => toggleSlot(day, s.code)}
                                    className={`inline-flex h-6 w-6 items-center justify-center rounded-md border transition ${
                                      on
                                        ? 'border-indigo-600 bg-indigo-600 text-white'
                                        : 'border-slate-300 bg-white text-transparent dark:border-slate-700 dark:bg-slate-950'
                                    }`}
                                  >
                                    <Check className="h-3.5 w-3.5" />
                                  </button>
                                </td>
                              );
                            })}
                            <td className="px-2 py-2 text-right">
                              <button
                                type="button"
                                onClick={() => toggleDayAll(day, dayCodes.length < slots.length)}
                                className="text-[11px] font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                              >
                                {dayCodes.length < slots.length ? 'All' : 'None'}
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Assigned Courses & Sections */}
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    Assigned Courses & Sections
                  </h3>
                  <select
                    value={assignSemester}
                    onChange={(e) => setAssignSemester(Number(e.target.value))}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium dark:border-slate-700 dark:bg-slate-950"
                  >
                    <option value={1}>Semester 1 Courses</option>
                    <option value={2}>Semester 2 Courses</option>
                  </select>
                </div>

                <div className="mt-2 max-h-72 space-y-2 overflow-y-auto rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                  {schedulableCourses.map((c) => {
                    const eligibleSecs = sections.filter(
                      (s) =>
                        s.year === c.year &&
                        s.is_active &&
                        (!c.elective_stream || s.stream === c.elective_stream)
                    );
                    if (eligibleSecs.length === 0) return null;
                    return (
                      <div
                        key={c.id}
                        className="flex flex-col justify-between gap-2 rounded-xl bg-slate-50/80 p-2.5 sm:flex-row sm:items-center dark:bg-slate-800/50"
                      >
                        <div className="text-xs">
                          <span className="font-bold text-slate-900 dark:text-white">
                            Y{c.year} • {c.code}
                          </span>{' '}
                          <span className="text-slate-600 dark:text-slate-300">{c.title}</span>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {eligibleSecs.map((sec) => {
                            const key = `${c.id}:${sec.id}`;
                            const checked = editPairs.has(key);
                            return (
                              <button
                                key={sec.id}
                                type="button"
                                onClick={() => togglePair(c.id, sec.id)}
                                className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
                                  checked
                                    ? 'border-indigo-600 bg-indigo-600 text-white'
                                    : 'border-slate-300 bg-white text-slate-600 hover:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300'
                                }`}
                              >
                                Sec {sec.name}
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          ) : (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900">
              Add or select a teacher to configure availability and course assignments.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
