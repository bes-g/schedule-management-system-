import React, { useMemo, useRef, useState } from 'react';
import {
  BookOpen,
  Building2,
  Coffee,
  Download,
  GraduationCap,
  Lock,
  Move,
  Printer,
  Unlock,
  Users,
  X,
} from 'lucide-react';
import { api, ApiError, type ScheduleConflict } from '../lib/api';
import type { Room, ScheduledSession, TimeSlotSummary } from '../types';

function conflictLines(err: unknown, fallback: string): ScheduleConflict[] {
  if (err instanceof ApiError && err.conflicts.length) return err.conflicts;
  const message = err instanceof ApiError ? err.message : fallback;
  return [{ code: 'error', message }];
}

export type ScheduleViewKind = 'section' | 'teacher' | 'room' | 'course';

interface TimetableGridProps {
  scheduleId?: number | null;
  title: string;
  academicYear?: number | null;
  semester?: number | null;
  workingDays: string[];
  lunchWindow?: { start?: string; end?: string; label?: string };
  timeSlots?: TimeSlotSummary[];
  sessions: ScheduledSession[];
  rooms?: Room[];
  editable?: boolean;
  onSessionUpdated?: (updated: ScheduledSession) => void;
}

const DAY_NAMES: Record<string, string> = {
  mon: 'Monday',
  tue: 'Tuesday',
  wed: 'Wednesday',
  thu: 'Thursday',
  fri: 'Friday',
  sat: 'Saturday',
  sun: 'Sunday',
};

const DEFAULT_ROW_BANDS = [
  { key: 'M1', label: '08:00 - 10:20', half: 'morning' },
  { key: 'M2', label: '10:30 - 12:00', half: 'morning' },
  { key: 'LUNCH', label: '12:00 - 13:30', half: 'lunch' },
  { key: 'A1', label: '13:30 - 15:50', half: 'afternoon' },
  { key: 'A2', label: '16:00 - 17:30', half: 'afternoon' },
];

export function TimetableGrid({
  scheduleId,
  title,
  academicYear,
  semester,
  workingDays,
  lunchWindow,
  timeSlots = [],
  sessions,
  rooms = [],
  editable = false,
  onSessionUpdated,
}: TimetableGridProps) {
  const [view, setView] = useState<ScheduleViewKind>('section');
  const [filterText, setFilterText] = useState('');
  const [yearFilter, setYearFilter] = useState<string>('all');
  const [editingSession, setEditingSession] = useState<ScheduledSession | null>(null);
  const [moveDay, setMoveDay] = useState('');
  const [moveSlotId, setMoveSlotId] = useState<number>(0);
  const [moveRoomId, setMoveRoomId] = useState<number>(0);
  const [moveErrors, setMoveErrors] = useState<ScheduleConflict[]>([]);
  const [savingMove, setSavingMove] = useState(false);
  const [draggingId, setDraggingId] = useState<number | null>(null);
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const [dragErrors, setDragErrors] = useState<ScheduleConflict[]>([]);
  const suppressDrag = useRef(false);

  const canDrag = Boolean(editable && scheduleId);

  const rowBands = useMemo(() => {
    const activeNormal = timeSlots.filter((s) => !s.is_extended_exception && s.is_active);
    if (activeNormal.length >= 2) {
      const morning = activeNormal.filter((s) => s.half_day === 'morning');
      const afternoon = activeNormal.filter((s) => s.half_day === 'afternoon');
      const lunchLbl = `${lunchWindow?.start || '12:00'} - ${lunchWindow?.end || '13:30'}`;
      return [
        ...morning.map((s) => ({ key: s.code, label: s.label, half: 'morning' })),
        { key: 'LUNCH', label: lunchLbl, half: 'lunch' },
        ...afternoon.map((s) => ({ key: s.code, label: s.label, half: 'afternoon' })),
      ];
    }
    const lunchLbl = `${lunchWindow?.start || '12:00'} - ${lunchWindow?.end || '13:30'}`;
    return DEFAULT_ROW_BANDS.map((r) => (r.key === 'LUNCH' ? { ...r, label: lunchLbl } : r));
  }, [timeSlots, lunchWindow]);

  const availableYears = useMemo(() => {
    const yrs = Array.from(new Set(sessions.map((s) => s.year))).sort((a, b) => a - b);
    return yrs;
  }, [sessions]);

  const entityTables = useMemo(() => {
    const groups = new Map<
      string,
      { title: string; subtitle: string; sortKey: string; items: ScheduledSession[]; roomId: number | null }
    >();

    if (view === 'section') {
      for (const s of sessions) {
        if (yearFilter !== 'all' && String(s.year) !== yearFilter) continue;
        const parts =
          s.sections && s.sections.length > 0
            ? s.sections
            : s.section_label
                .split('&')
                .map((p) => p.trim())
                .filter(Boolean);
        for (const secName of parts) {
          const key = `${s.year}::${secName}`;
          if (!groups.has(key)) {
            groups.set(key, {
              title: `Year ${s.year} — Section ${secName}`,
              subtitle: `Engineering Cohort Timetable • Year ${s.year}`,
              sortKey: `${String(s.year).padStart(2, '0')}_${secName}`,
              items: [],
              roomId: null,
            });
          }
          groups.get(key)!.items.push(s);
        }
      }
    } else if (view === 'teacher') {
      for (const s of sessions) {
        const tname = s.teacher_name || 'TBA';
        if (!groups.has(tname)) {
          groups.set(tname, {
            title: `Instructor: ${tname}`,
            subtitle: 'Faculty Teaching Schedule',
            sortKey: tname === 'TBA' ? 'zzz' : tname.toLowerCase(),
            items: [],
            roomId: null,
          });
        }
        groups.get(tname)!.items.push(s);
      }
    } else if (view === 'room') {
      for (const s of sessions) {
        const key = `${s.room_type}::${s.room_name}`;
        const roomId = s.room_id ?? rooms.find((room) => room.name === s.room_name)?.id ?? null;
        if (!groups.has(key)) {
          groups.set(key, {
            title: `Room ${s.room_name}`,
            subtitle: `Facility Type: ${s.room_type}`,
            sortKey: `${s.room_type}_${s.room_name}`,
            items: [],
            roomId,
          });
        } else if (groups.get(key)!.roomId == null && roomId != null) {
          groups.get(key)!.roomId = roomId;
        }
        groups.get(key)!.items.push(s);
      }
    } else {
      for (const s of sessions) {
        if (yearFilter !== 'all' && String(s.year) !== yearFilter) continue;
        const key = `${s.year}::${s.course_code}`;
        if (!groups.has(key)) {
          groups.set(key, {
            title: `${s.course_code} — ${s.course_title}`,
            subtitle: `Year ${s.year} • Room Type: ${s.room_type}`,
            sortKey: `${String(s.year).padStart(2, '0')}_${s.course_code}`,
            items: [],
            roomId: null,
          });
        }
        groups.get(key)!.items.push(s);
      }
    }

    const q = filterText.trim().toLowerCase();
    return Array.from(groups.values())
      .filter((g) => !q || g.title.toLowerCase().includes(q) || g.subtitle.toLowerCase().includes(q))
      .sort((a, b) => a.sortKey.localeCompare(b.sortKey));
  }, [sessions, view, filterText, yearFilter, rooms]);

  function openEditModal(sess: ScheduledSession) {
    setEditingSession(sess);
    setMoveDay(sess.day);
    setMoveSlotId(sess.time_slot_id || timeSlots[0]?.id || 0);
    setMoveRoomId(sess.room_id || 0);
    setMoveErrors([]);
  }

  async function handleToggleLock(sess: ScheduledSession) {
    if (!scheduleId || !sess.time_slot_id) return;
    try {
      const updated = await api.moveOrLockSession(scheduleId, sess.id, {
        day: sess.day,
        slot_id: sess.time_slot_id,
        room_id: sess.room_id,
        is_locked: !sess.is_locked,
      });
      onSessionUpdated?.(updated);
    } catch (err) {
      const lines = conflictLines(err, 'Unable to lock/unlock session.');
      alert(lines.map((item) => item.message).join('\n'));
    }
  }

  async function handleSaveMove(e: React.FormEvent) {
    e.preventDefault();
    if (!scheduleId || !editingSession) return;
    setSavingMove(true);
    setMoveErrors([]);
    try {
      const updated = await api.moveOrLockSession(scheduleId, editingSession.id, {
        day: moveDay,
        slot_id: moveSlotId,
        room_id: moveRoomId || editingSession.room_id,
        is_locked: editingSession.is_locked,
      });
      onSessionUpdated?.(updated);
      setEditingSession(null);
    } catch (err) {
      setMoveErrors(conflictLines(err, 'Slot conflict detected.'));
    } finally {
      setSavingMove(false);
    }
  }

  function clearDrag() {
    setDraggingId(null);
    setDropTarget(null);
  }

  async function handleCellDrop(sessionId: number, day: string, slotCode: string, targetRoomId: number | null) {
    if (!canDrag || !scheduleId) return;
    const sess = sessions.find((item) => item.id === sessionId);
    const slot = timeSlots.find((item) => item.code === slotCode && item.is_active);
    if (!sess || !sess.time_slot_id) {
      setDragErrors([{ code: 'error', message: 'That class cannot be moved.' }]);
      return;
    }
    if (!slot) {
      setDragErrors([{ code: 'error', message: `No time slot matches ${slotCode}.` }]);
      return;
    }

    const roomId = view === 'room' ? targetRoomId : sess.room_id;
    if (view === 'room' && roomId == null) {
      setDragErrors([{ code: 'error', message: 'That room could not be identified.' }]);
      return;
    }

    const sameCell = sess.day === day && sess.time_slot_id === slot.id && (view !== 'room' || sess.room_id === roomId);
    if (sameCell) return;

    try {
      const updated = await api.moveOrLockSession(scheduleId, sess.id, {
        day,
        slot_id: slot.id,
        room_id: roomId,
        is_locked: sess.is_locked,
      });
      setDragErrors([]);
      onSessionUpdated?.(updated);
    } catch (err) {
      setDragErrors(conflictLines(err, 'Slot conflict detected.'));
    }
  }

  const pdfSupportedView = view === 'course' ? 'section' : view;

  return (
    <div className="space-y-4">
      {/* Toolbar (hidden on print) */}
      <div className="no-print flex flex-col justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card lg:flex-row lg:items-center dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { id: 'section' as const, label: 'By Year & Section', icon: GraduationCap },
            { id: 'teacher' as const, label: 'By Teacher', icon: Users },
            { id: 'room' as const, label: 'By Room', icon: Building2 },
            { id: 'course' as const, label: 'By Course', icon: BookOpen },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = view === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setView(tab.id)}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  active
                    ? 'bg-indigo-600 text-white shadow-xs'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(view === 'section' || view === 'course') && availableYears.length > 1 && (
            <select
              value={yearFilter}
              onChange={(e) => setYearFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              <option value="all">All Years</option>
              {availableYears.map((yr) => (
                <option key={yr} value={String(yr)}>
                  Year {yr}
                </option>
              ))}
            </select>
          )}

          <input
            type="text"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            placeholder={`Filter ${view}...`}
            className="w-40 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-950"
          />

          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <Printer className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
            <span>Print A4</span>
          </button>

          {scheduleId && (
            <a
              href={api.schedulePdfUrl(scheduleId, pdfSupportedView)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download PDF</span>
            </a>
          )}
        </div>
      </div>

      {dragErrors.length > 0 && (
        <div className="no-print rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
          <ul className="list-disc space-y-1 pl-4">
            {dragErrors.map((item, index) => (
              <li key={`${item.code}-${index}`}>{item.message}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Timetable Sheets (one per entity; each prints on its own A4 landscape page) */}
      {entityTables.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
          No timetable blocks match the current view or filter.
        </div>
      ) : (
        <div className="space-y-6">
          {entityTables.map((group) => {
            const cellMap = new Map<string, ScheduledSession[]>();
            const coveredByExtended = new Set<string>();

            for (const s of group.items) {
              if (s.slot_code === 'M_FULL') {
                const firstMorning = rowBands.find((r) => r.half === 'morning')?.key || 'M1';
                const k = `${s.day}::${firstMorning}`;
                cellMap.set(k, [...(cellMap.get(k) || []), s]);
                const secondMorning = rowBands.filter((r) => r.half === 'morning')[1]?.key;
                if (secondMorning) coveredByExtended.add(`${s.day}::${secondMorning}`);
              } else if (s.slot_code === 'A_FULL') {
                const firstAft = rowBands.find((r) => r.half === 'afternoon')?.key || 'A1';
                const k = `${s.day}::${firstAft}`;
                cellMap.set(k, [...(cellMap.get(k) || []), s]);
                const secondAft = rowBands.filter((r) => r.half === 'afternoon')[1]?.key;
                if (secondAft) coveredByExtended.add(`${s.day}::${secondAft}`);
              } else {
                const k = `${s.day}::${s.slot_code}`;
                cellMap.set(k, [...(cellMap.get(k) || []), s]);
              }
            }

            return (
              <div
                key={group.sortKey + group.title}
                className="print-sheet overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card sm:p-5 dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-2.5 dark:border-slate-800">
                  <div>
                    <h3 className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
                      {group.title}
                    </h3>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {group.subtitle} • {title}
                      {academicYear ? ` (${academicYear}/${academicYear + 1} • Sem ${semester})` : ''}
                    </p>
                  </div>
                  <span className="text-[11px] font-medium text-slate-400">
                    {group.items.length} weekly session(s)
                  </span>
                </div>

                <div className="overflow-x-auto">
                  <table className="print-timetable w-full min-w-[720px] table-fixed border-collapse text-xs">
                    <thead>
                      <tr className="bg-slate-800 text-white dark:bg-slate-950">
                        <th className="w-32 border border-slate-700 px-2.5 py-2 text-left font-semibold">
                          Time Slot
                        </th>
                        {workingDays.map((day) => (
                          <th
                            key={day}
                            className="border border-slate-700 px-2 py-2 text-center font-semibold"
                          >
                            {DAY_NAMES[day] || day}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {rowBands.map((band) => {
                        if (band.key === 'LUNCH') {
                          return (
                            <tr
                              key="LUNCH"
                              className="bg-amber-50/80 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300"
                            >
                              <td className="border border-slate-200 px-2.5 py-2 font-semibold tabular-nums dark:border-slate-800">
                                {band.label}
                              </td>
                              <td
                                colSpan={workingDays.length}
                                className="border border-slate-200 px-2 py-2 text-center font-semibold tracking-wide dark:border-slate-800"
                              >
                                <span className="inline-flex items-center gap-1.5">
                                  <Coffee className="h-3.5 w-3.5" />
                                  Lunch Break ({band.label})
                                </span>
                              </td>
                            </tr>
                          );
                        }

                        return (
                          <tr key={band.key}>
                            <td className="border border-slate-200 bg-slate-50/80 px-2.5 py-3 align-middle font-semibold tabular-nums text-slate-700 dark:border-slate-800 dark:bg-slate-800/50 dark:text-slate-300">
                              {band.label}
                            </td>
                            {workingDays.map((day) => {
                              const cellKey = `${day}::${band.key}`;
                              if (coveredByExtended.has(cellKey)) {
                                return null;
                              }
                              const items = cellMap.get(cellKey) || [];
                              const hasExtended = items.some(
                                (s) => s.slot_code === 'M_FULL' || s.slot_code === 'A_FULL'
                              );
                              const targetKey = `${group.sortKey}::${cellKey}`;
                              const isDropTarget = canDrag && dropTarget === targetKey;

                              return (
                                <td
                                  key={cellKey}
                                  rowSpan={hasExtended ? 2 : 1}
                                  onDragOver={
                                    canDrag
                                      ? (event) => {
                                          event.preventDefault();
                                          event.dataTransfer.dropEffect = 'move';
                                          setDropTarget((current) => (current === targetKey ? current : targetKey));
                                        }
                                      : undefined
                                  }
                                  onDragLeave={
                                    canDrag
                                      ? (event) => {
                                          const next = event.relatedTarget;
                                          if (next instanceof Node && event.currentTarget.contains(next)) return;
                                          setDropTarget((current) => (current === targetKey ? null : current));
                                        }
                                      : undefined
                                  }
                                  onDrop={
                                    canDrag
                                      ? (event) => {
                                          event.preventDefault();
                                          const raw = event.dataTransfer.getData('text/plain');
                                          const sessionId = Number(raw || draggingId);
                                          clearDrag();
                                          if (!Number.isFinite(sessionId)) return;
                                          if (items.some((item) => item.id === sessionId)) return;
                                          void handleCellDrop(sessionId, day, band.key, group.roomId);
                                        }
                                      : undefined
                                  }
                                  className={`h-24 border border-slate-200 p-1.5 align-top dark:border-slate-800 ${
                                    isDropTarget ? 'bg-indigo-50 ring-2 ring-inset ring-indigo-400 dark:bg-indigo-500/10' : ''
                                  }`}
                                >
                                  {items.length > 0 && (
                                    <div className="flex h-full flex-col gap-1.5">
                                      {items.map((sess) => (
                                        <div
                                          key={sess.id}
                                          draggable={canDrag}
                                          role="group"
                                          aria-label={`${sess.course_code} on ${DAY_NAMES[sess.day] || sess.day} ${sess.slot_label}`}
                                          onMouseDown={() => {
                                            suppressDrag.current = false;
                                          }}
                                          onDragStart={(event) => {
                                            if (suppressDrag.current) {
                                              event.preventDefault();
                                              return;
                                            }
                                            event.dataTransfer.setData('text/plain', String(sess.id));
                                            event.dataTransfer.effectAllowed = 'move';
                                            setDraggingId(sess.id);
                                            setDragErrors([]);
                                          }}
                                          onDragEnd={() => {
                                            suppressDrag.current = false;
                                            clearDrag();
                                          }}
                                          style={{
                                            backgroundColor: `${sess.course_color}18`,
                                            borderLeftColor: sess.course_color,
                                          }}
                                          className={`group relative flex flex-1 flex-col justify-between rounded-lg border border-slate-200/70 border-l-4 p-2 dark:border-slate-700/70 ${
                                            canDrag ? 'cursor-grab active:cursor-grabbing' : ''
                                          } ${draggingId === sess.id ? 'opacity-40' : ''}`}
                                        >
                                          <div>
                                            <div className="flex items-start justify-between gap-1">
                                              <span className="font-bold text-slate-900 dark:text-white">
                                                {sess.course_code}
                                              </span>
                                              {editable && scheduleId && (
                                                <div className="no-print flex items-center gap-0.5 opacity-80 transition group-hover:opacity-100">
                                                  <button
                                                    type="button"
                                                    draggable={false}
                                                    onMouseDown={(event) => {
                                                      suppressDrag.current = true;
                                                      event.stopPropagation();
                                                    }}
                                                    onClick={() => handleToggleLock(sess)}
                                                    title={sess.is_locked ? 'Unlock slot' : 'Lock slot'}
                                                    className="rounded p-0.5 text-slate-500 hover:bg-white/70 hover:text-indigo-600 dark:hover:bg-slate-800"
                                                  >
                                                    {sess.is_locked ? (
                                                      <Lock className="h-3 w-3 text-amber-600" />
                                                    ) : (
                                                      <Unlock className="h-3 w-3" />
                                                    )}
                                                  </button>
                                                  <button
                                                    type="button"
                                                    draggable={false}
                                                    onMouseDown={(event) => {
                                                      suppressDrag.current = true;
                                                      event.stopPropagation();
                                                    }}
                                                    onClick={() => openEditModal(sess)}
                                                    title="Move session"
                                                    className="rounded p-0.5 text-slate-500 hover:bg-white/70 hover:text-indigo-600 dark:hover:bg-slate-800"
                                                  >
                                                    <Move className="h-3 w-3" />
                                                  </button>
                                                </div>
                                              )}
                                            </div>
                                            <div className="mt-0.5 line-clamp-2 text-[11px] font-medium leading-tight text-slate-700 dark:text-slate-200">
                                              {sess.course_title}
                                            </div>
                                          </div>

                                          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1 text-[10px] font-medium text-slate-600 dark:text-slate-300">
                                            {view === 'section' && (
                                              <>
                                                <span className="rounded bg-white/80 px-1.5 py-0.5 font-semibold text-slate-800 dark:bg-slate-800 dark:text-slate-100">
                                                  Rm {sess.room_name}
                                                </span>
                                                <span className="truncate">{sess.teacher_name}</span>
                                              </>
                                            )}
                                            {view === 'teacher' && (
                                              <>
                                                <span className="rounded bg-white/80 px-1.5 py-0.5 font-semibold text-slate-800 dark:bg-slate-800 dark:text-slate-100">
                                                  Y{sess.year} • {sess.section_label}
                                                </span>
                                                <span>Rm {sess.room_name}</span>
                                              </>
                                            )}
                                            {view === 'room' && (
                                              <>
                                                <span className="rounded bg-white/80 px-1.5 py-0.5 font-semibold text-slate-800 dark:bg-slate-800 dark:text-slate-100">
                                                  Y{sess.year} • {sess.section_label}
                                                </span>
                                                <span className="truncate">{sess.teacher_name}</span>
                                              </>
                                            )}
                                            {view === 'course' && (
                                              <>
                                                <span className="rounded bg-white/80 px-1.5 py-0.5 font-semibold text-slate-800 dark:bg-slate-800 dark:text-slate-100">
                                                  Sec {sess.section_label} • Rm {sess.room_name}
                                                </span>
                                                <span className="truncate">{sess.teacher_name}</span>
                                              </>
                                            )}
                                          </div>
                                          {(sess.slot_code === 'M_FULL' || sess.slot_code === 'A_FULL') && (
                                            <div className="mt-1 text-[10px] font-semibold text-indigo-700 dark:text-indigo-300">
                                              4h Extended ({sess.start_time}-{sess.end_time})
                                            </div>
                                          )}
                                        </div>
                                      ))}
                                    </div>
                                  )}
                                </td>
                              );
                            })}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Move / Edit Session Modal */}
      {editingSession && (
        <div className="no-print fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-elevated dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  Move Session: {editingSession.course_code}
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Year {editingSession.year} • Section {editingSession.section_label} ({editingSession.teacher_name})
                </p>
              </div>
              <button
                type="button"
                onClick={() => setEditingSession(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSaveMove} className="mt-4 space-y-3.5 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">Day</label>
                <select
                  value={moveDay}
                  onChange={(e) => setMoveDay(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                >
                  {workingDays.map((d) => (
                    <option key={d} value={d}>
                      {DAY_NAMES[d] || d}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">Time Slot</label>
                <select
                  value={moveSlotId}
                  onChange={(e) => setMoveSlotId(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                >
                  {timeSlots.map((sl) => (
                    <option key={sl.id} value={sl.id}>
                      {sl.code} — {sl.label}
                    </option>
                  ))}
                </select>
              </div>

              {rooms.length > 0 && (
                <div>
                  <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">
                    Room (requires {editingSession.room_type})
                  </label>
                  <select
                    value={moveRoomId}
                    onChange={(e) => setMoveRoomId(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  >
                    {rooms
                      .filter((r) => r.is_active && r.room_type === editingSession.room_type)
                      .map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name} (cap {r.capacity})
                        </option>
                      ))}
                  </select>
                </div>
              )}

              {moveErrors.length > 0 && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
                  <ul className="list-disc space-y-1 pl-4">
                    {moveErrors.map((item, index) => (
                      <li key={`${item.code}-${index}`}>{item.message}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditingSession(null)}
                  className="rounded-xl border border-slate-200 px-4 py-2 font-medium text-slate-600 dark:border-slate-700 dark:text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingMove}
                  className="rounded-xl bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-500 disabled:opacity-60"
                >
                  {savingMove ? 'Checking...' : 'Move & Validate'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
