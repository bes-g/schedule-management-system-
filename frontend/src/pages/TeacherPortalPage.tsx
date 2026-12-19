import React, { useEffect, useMemo, useState } from 'react';
import { CalendarDays, LogOut, Save, Send } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type {
  ChangeRequestType,
  ScheduledSession,
  ScheduleSuggestion,
  TeacherChangeRequest,
  TeacherWeek,
} from '../types';

const DAY_NAMES: Record<string, string> = {
  mon: 'Monday',
  tue: 'Tuesday',
  wed: 'Wednesday',
  thu: 'Thursday',
  fri: 'Friday',
  sat: 'Saturday',
  sun: 'Sunday',
};

const REQUEST_LABELS: Record<ChangeRequestType, string> = {
  reschedule: 'Reschedule',
  swap_room: 'Swap room',
  cancel: 'Cancel',
  makeup: 'Makeup',
};

export function TeacherPortalPage({ onLogout }: { onLogout: () => void }) {
  const [week, setWeek] = useState<TeacherWeek | null>(null);
  const [requests, setRequests] = useState<TeacherChangeRequest[]>([]);
  const [selectedSession, setSelectedSession] = useState<ScheduledSession | null>(null);
  const [requestType, setRequestType] = useState<ChangeRequestType>('reschedule');
  const [reason, setReason] = useState('');
  const [targetDay, setTargetDay] = useState('');
  const [targetSlot, setTargetSlot] = useState('');
  const [targetRoom, setTargetRoom] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [availability, setAvailability] = useState<Record<string, string[]>>({});
  const [availabilitySaving, setAvailabilitySaving] = useState(false);
  const [suggestions, setSuggestions] = useState<ScheduleSuggestion[]>([]);

  async function load() {
    setLoading(true);
    try {
      const [weekData, requestData, availabilityData] = await Promise.all([
        api.getTeacherWeek(),
        api.getChangeRequests(),
        api.getTeacherAvailability(),
      ]);
      setWeek(weekData);
      setRequests(requestData);
      setAvailability(availabilityData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load your teaching week.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const sessions = useMemo(() => {
    const dayOrder = new Map((week?.working_days || []).map((day, index) => [day, index]));
    return [...(week?.sessions || [])].sort(
      (a, b) =>
        (dayOrder.get(a.day) ?? 99) - (dayOrder.get(b.day) ?? 99) ||
        a.start_time.localeCompare(b.start_time),
    );
  }, [week]);

  async function openRequest(session: ScheduledSession) {
    setSelectedSession(session);
    setRequestType('reschedule');
    setReason('');
    setTargetDay(session.day);
    setTargetSlot(String(session.time_slot_id || week?.time_slots[0]?.id || ''));
    setTargetRoom(String(session.room_id || week?.rooms[0]?.id || ''));
    setError(null);
    setNotice(null);
    setSuggestions([]);
    try {
      setSuggestions(await api.getSessionSuggestions(session.id));
    } catch (err) {
      setSuggestions([]);
    }
  }

  function toggleAvailability(day: string, slotCode: string) {
    const selected = new Set(availability[day] || []);
    if (selected.has(slotCode)) selected.delete(slotCode);
    else selected.add(slotCode);
    setAvailability({ ...availability, [day]: Array.from(selected) });
  }

  async function saveAvailability() {
    setAvailabilitySaving(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await api.setTeacherAvailability(availability);
      setAvailability(saved);
      setNotice('Your availability was saved.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save availability.');
    } finally {
      setAvailabilitySaving(false);
    }
  }

  async function submitRequest(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedSession) return;
    setError(null);
    setNotice(null);
    setSaving(true);
    try {
      await api.createChangeRequest({
        session_id: selectedSession.id,
        request_type: requestType,
        reason,
        ...(requestType === 'cancel'
          ? {}
          : {
              target_day: targetDay,
              target_time_slot_id: Number(targetSlot),
              target_room_id: Number(targetRoom),
            }),
      });
      setNotice('Your request was submitted and is pending review.');
      setSelectedSession(null);
      setRequests(await api.getChangeRequests());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to submit your request.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="min-h-screen bg-slate-50 p-4 dark:bg-slate-950 sm:p-8">
      <div className="mx-auto max-w-5xl space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">My Teaching Week</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {week?.name || 'Published schedule'} — request changes without changing the live timetable.
            </p>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </header>

        {error && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}
        {notice && (
          <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
            {notice}
          </div>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-slate-900 dark:text-white">My Availability</h2>
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Mark the day and slot combinations where you can teach.
              </p>
            </div>
            <button
              type="button"
              disabled={availabilitySaving || loading}
              onClick={() => void saveAvailability()}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              <Save className="h-4 w-4" />
              Save availability
            </button>
          </div>
          {loading ? (
            <div className="mt-4 text-sm text-slate-500">Loading availability…</div>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full border-collapse text-sm">
                <thead>
                  <tr>
                    <th className="p-2 text-left text-xs text-slate-500">Day</th>
                    {(week?.time_slots || []).filter((slot) => slot.is_active).map((slot) => (
                      <th key={slot.id} className="p-2 text-center text-xs text-slate-500">{slot.code}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(week?.working_days || []).map((day) => (
                    <tr key={day} className="border-t border-slate-100 dark:border-slate-800">
                      <th className="p-2 text-left text-xs font-semibold text-slate-700 dark:text-slate-300">
                        {DAY_NAMES[day] || day}
                      </th>
                      {(week?.time_slots || []).filter((slot) => slot.is_active).map((slot) => (
                        <td key={slot.id} className="p-2 text-center">
                          <input
                            type="checkbox"
                            checked={(availability[day] || []).includes(slot.code)}
                            onChange={() => toggleAvailability(day, slot.code)}
                            aria-label={`${DAY_NAMES[day] || day} ${slot.code}`}
                          />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="space-y-3">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900 dark:text-white">
            <CalendarDays className="h-5 w-5" />
            Published sessions
          </h2>
          {loading ? (
            <div className="rounded-2xl bg-white p-6 text-sm text-slate-500 dark:bg-slate-900">Loading week…</div>
          ) : !week?.found ? (
            <div className="rounded-2xl bg-white p-6 text-sm text-slate-500 dark:bg-slate-900">
              There is no published schedule yet.
            </div>
          ) : sessions.length === 0 ? (
            <div className="rounded-2xl bg-white p-6 text-sm text-slate-500 dark:bg-slate-900">
              No sessions are assigned to you in the published week.
            </div>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {sessions.map((session) => (
                <article key={session.id} className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
                        {DAY_NAMES[session.day] || session.day} · {session.start_time}–{session.end_time}
                      </p>
                      <h3 className="mt-1 font-bold text-slate-900 dark:text-white">
                        {session.course_code} — {session.course_title}
                      </h3>
                      <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                        {session.room_name} · Year {session.year}, Section {session.section_label}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => openRequest(session)}
                      className="shrink-0 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
                    >
                      Request change
                    </button>
                  </div>
                  {selectedSession?.id === session.id && (
                    <form onSubmit={submitRequest} className="mt-4 space-y-3 border-t border-slate-200 pt-4 dark:border-slate-700">
                      <label className="block text-xs font-medium text-slate-600 dark:text-slate-300">
                        Request type
                        <select
                          value={requestType}
                          onChange={(event) => setRequestType(event.target.value as ChangeRequestType)}
                          className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                        >
                          {Object.entries(REQUEST_LABELS).map(([value, label]) => (
                            <option key={value} value={value}>{label}</option>
                          ))}
                        </select>
                      </label>
                      <label className="block text-xs font-medium text-slate-600 dark:text-slate-300">
                        Reason
                        <textarea
                          required
                          value={reason}
                          onChange={(event) => setReason(event.target.value)}
                          rows={2}
                          className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                        />
                      </label>
                      {requestType !== 'cancel' && (
                        <div className="grid gap-2 sm:grid-cols-3">
                          <label className="text-xs font-medium text-slate-600 dark:text-slate-300">
                            Desired day
                            <select
                              required
                              value={targetDay}
                              onChange={(event) => setTargetDay(event.target.value)}
                              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                            >
                              {(week?.working_days || []).map((day) => (
                                <option key={day} value={day}>{DAY_NAMES[day] || day}</option>
                              ))}
                            </select>
                          </label>
                          <label className="text-xs font-medium text-slate-600 dark:text-slate-300">
                            Desired slot
                            <select
                              required
                              value={targetSlot}
                              onChange={(event) => setTargetSlot(event.target.value)}
                              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                            >
                              {(week?.time_slots || []).map((slot) => (
                                <option key={slot.id} value={slot.id}>{slot.label}</option>
                              ))}
                            </select>
                          </label>
                          <label className="text-xs font-medium text-slate-600 dark:text-slate-300">
                            Desired room
                            <select
                              required
                              value={targetRoom}
                              onChange={(event) => setTargetRoom(event.target.value)}
                              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                            >
                              {(week?.rooms || []).map((room) => (
                                <option key={room.id} value={room.id}>{room.name}</option>
                              ))}
                            </select>
                          </label>
                        </div>
                      )}
                      {requestType !== 'cancel' && (
                        <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-700">
                          <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">Conflict-free suggestions</p>
                          {suggestions.length === 0 ? (
                            <p className="mt-1 text-xs text-slate-500">No free combinations found.</p>
                          ) : (
                            <div className="mt-2 flex max-h-32 flex-wrap gap-2 overflow-y-auto">
                              {suggestions.map((suggestion) => (
                                <button
                                  key={`${suggestion.day}-${suggestion.slot_id}-${suggestion.room_id}`}
                                  type="button"
                                  onClick={() => {
                                    setTargetDay(suggestion.day);
                                    setTargetSlot(String(suggestion.slot_id));
                                    setTargetRoom(String(suggestion.room_id));
                                  }}
                                  className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-100 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300"
                                >
                                  {DAY_NAMES[suggestion.day] || suggestion.day} · {suggestion.slot_code} · {suggestion.room_name}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                      <div className="flex justify-end gap-2">
                        <button type="button" onClick={() => setSelectedSession(null)} className="rounded-lg px-3 py-2 text-xs font-semibold text-slate-600">
                          Close
                        </button>
                        <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white disabled:opacity-60">
                          <Send className="h-3.5 w-3.5" />
                          {saving ? 'Submitting…' : 'Submit request'}
                        </button>
                      </div>
                    </form>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white">My change requests</h2>
          {requests.length === 0 ? (
            <div className="rounded-2xl bg-white p-5 text-sm text-slate-500 dark:bg-slate-900">No requests submitted.</div>
          ) : (
            <div className="space-y-2">
              {requests.map((request) => (
                <article key={request.id} className="flex flex-wrap items-start justify-between gap-2 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                      {REQUEST_LABELS[request.request_type]} · Session #{request.session_id}
                    </h3>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{request.reason}</p>
                  </div>
                  <span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-semibold text-amber-800">{request.status}</span>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
