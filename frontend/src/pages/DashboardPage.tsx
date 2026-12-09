import React, { useEffect, useMemo, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import { getHatchClass } from '../components/HatchSwatch';
import { api } from '../lib/api';
import { useStrings } from '../lib/i18n';
import type {
  Course,
  DashboardSummary,
  NavPage,
  ScheduleDetail,
  ScheduledSession,
  Teacher,
} from '../types';

interface DashboardPageProps {
  data: DashboardSummary | null;
  loading: boolean;
  onNavigate: (page: NavPage) => void;
}

const SOFT_COURSE_TINTS = [
  '#D9EEDF',
  '#DDE8F7',
  '#F8E7C9',
  '#F3D9E4',
  '#E6E0F5',
  '#D4ECEC',
];

const AVATAR_TINTS = ['#D9EEDF', '#DDE8F7', '#F8E7C9', '#F3D9E4', '#E6E0F5'];

const DAY_SHORT: Record<string, string> = {
  mon: 'Mon',
  tue: 'Tue',
  wed: 'Wed',
  thu: 'Thu',
  fri: 'Fri',
  sat: 'Sat',
  sun: 'Sun',
};

function pickCourseTint(code: string): string {
  let hash = 0;
  for (let i = 0; i < code.length; i++) {
    hash = (hash * 31 + code.charCodeAt(i)) >>> 0;
  }
  return SOFT_COURSE_TINTS[hash % SOFT_COURSE_TINTS.length];
}

function getInitials(name: string): string {
  const parts = name
    .replace(/^(Mr\.|Ms\.|Mrs\.|Dr\.|Prof\.)\s*/i, '')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return 'T';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function toMinutes(hhmm: string): number {
  const [h, m] = hhmm.split(':').map(Number);
  return h * 60 + m;
}

function countClashes(sessions: ScheduledSession[]): number {
  let clashes = 0;
  for (let i = 0; i < sessions.length; i++) {
    const a = sessions[i];
    const aStart = toMinutes(a.start_time);
    const aEnd = toMinutes(a.end_time);
    for (let j = i + 1; j < sessions.length; j++) {
      const b = sessions[j];
      if (a.day !== b.day) continue;
      const bStart = toMinutes(b.start_time);
      const bEnd = toMinutes(b.end_time);
      if (!(aStart < bEnd && bStart < aEnd)) continue;
      if (
        (a.teacher_name !== 'TBA' && a.teacher_name === b.teacher_name) ||
        a.room_name === b.room_name
      ) {
        clashes += 1;
      }
    }
  }
  return clashes;
}

export function DashboardPage({ data, loading, onNavigate }: DashboardPageProps) {
  const t = useStrings('en');
  const [latestSchedule, setLatestSchedule] = useState<ScheduleDetail | null>(null);
  const [courses, setCourses] = useState<Course[]>([]);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [selectedSectionKey, setSelectedSectionKey] = useState<string>('');

  useEffect(() => {
    let active = true;
    async function loadDetails() {
      try {
        const [scheds, courseList, teacherList] = await Promise.all([
          api.getSchedules(),
          api.getCourses(),
          api.getTeachers(),
        ]);
        if (!active) return;
        setCourses(courseList);
        setTeachers(teacherList);
        const targetId = data?.published_schedule_id ?? scheds[0]?.id ?? null;
        if (targetId) {
          const detail = await api.getScheduleDetail(targetId);
          if (active) setLatestSchedule(detail);
        } else {
          setLatestSchedule(null);
        }
      } catch {
        // Keep core KPI summary visible if details fail
      }
    }
    void loadDetails();
    return () => {
      active = false;
    };
  }, [data?.published_schedule_id, data?.saved_schedules_count]);

  const sectionOptions = useMemo(() => {
    if (!latestSchedule) return [];
    const seen = new Map<string, { key: string; year: number; section: string; label: string }>();
    for (const s of latestSchedule.sessions) {
      const parts =
        s.sections && s.sections.length > 0
          ? s.sections
          : s.section_label
              .split('&')
              .map((p) => p.trim())
              .filter(Boolean);
      for (const sec of parts) {
        const key = `${s.year}::${sec}`;
        if (!seen.has(key)) {
          seen.set(key, {
            key,
            year: s.year,
            section: sec,
            label: `Year ${s.year}, Section ${sec}`,
          });
        }
      }
    }
    return Array.from(seen.values()).sort((a, b) =>
      a.year !== b.year ? a.year - b.year : a.section.localeCompare(b.section)
    );
  }, [latestSchedule]);

  const activeSection =
    sectionOptions.find((o) => o.key === selectedSectionKey) || sectionOptions[0] || null;

  const sheetSessions = useMemo(() => {
    if (!latestSchedule || !activeSection) return [];
    return latestSchedule.sessions.filter((s) => {
      if (s.year !== activeSection.year) return false;
      const parts =
        s.sections && s.sections.length > 0
          ? s.sections
          : s.section_label
              .split('&')
              .map((p) => p.trim())
              .filter(Boolean);
      return parts.includes(activeSection.section);
    });
  }, [latestSchedule, activeSection]);

  const sheetDays = latestSchedule?.working_days?.length
    ? latestSchedule.working_days
    : data?.working_days || ['mon', 'tue', 'wed', 'thu', 'fri'];

  const activeNormalSlots = useMemo(() => {
    const raw = latestSchedule?.time_slots?.length
      ? latestSchedule.time_slots
      : data?.time_slots || [];
    const normals = raw.filter((s) => !s.is_extended_exception && s.is_active);
    return {
      morning: normals.filter((s) => s.half_day === 'morning'),
      afternoon: normals.filter((s) => s.half_day === 'afternoon'),
    };
  }, [latestSchedule, data?.time_slots]);

  const tbaCoursesCount = useMemo(() => {
    const activeSchedCourses = courses.filter((c) => c.is_active && c.required_room_type !== 'none');
    return activeSchedCourses.filter((c) => !c.assignments.some((a) => a.teacher_id !== null)).length;
  }, [courses]);

  const clashCount = useMemo(() => {
    if (!latestSchedule) return 0;
    return countClashes(latestSchedule.sessions);
  }, [latestSchedule]);

  // Room use by day chart data computed from real sessions
  const dayBars = useMemo(() => {
    const counts = sheetDays.map((d) => {
      const mins = (latestSchedule?.sessions || [])
        .filter((s) => s.day === d)
        .reduce((acc, s) => acc + Math.max(60, toMinutes(s.end_time) - toMinutes(s.start_time)), 0);
      return { day: d, label: DAY_SHORT[d] || d, mins };
    });
    const maxMins = Math.max(1, ...counts.map((c) => c.mins));
    const sortedVals = [...new Set(counts.map((c) => c.mins))].sort((a, b) => b - a);
    const peakVal = sortedVals[0] ?? 0;
    const midVal = sortedVals[1] ?? -1;

    return counts.map((c) => {
      const heightPx = c.mins === 0 ? 28 : Math.max(36, Math.round((c.mins / maxMins) * 132));
      const styleKind =
        c.mins > 0 && c.mins === peakVal
          ? 'peak'
          : c.mins > 0 && c.mins === midVal
          ? 'mid'
          : 'hatched';
      return { ...c, heightPx, styleKind };
    });
  }, [sheetDays, latestSchedule]);

  // Semicircle gauge percentages computed from real active rooms & sessions
  const gaugeMetrics = useMemo(() => {
    const totalRooms = Math.max(1, data?.active_rooms || 1);
    const normalSlotsPerWeek =
      Math.max(1, (activeNormalSlots.morning.length + activeNormalSlots.afternoon.length) * sheetDays.length);
    const totalRoomCapacitySlots = totalRooms * normalSlotsPerWeek;

    const sessions = latestSchedule?.sessions || [];
    const generalUsed = sessions.filter((s) => s.room_type === 'general').length;
    const heldSpecial = sessions.filter((s) => s.room_type !== 'general').length;

    const usedPct = Math.min(88, Math.max(0, Math.round((generalUsed / totalRoomCapacitySlots) * 100)));
    const heldPct = Math.min(96 - usedPct, Math.max(0, Math.round((heldSpecial / totalRoomCapacitySlots) * 100)));
    const freePct = Math.max(0, 100 - usedPct - heldPct);

    const generalRooms = Math.max(1, data?.rooms_by_type?.general || totalRooms);
    const generalUsedPct = Math.min(100, Math.round((generalUsed / (generalRooms * normalSlotsPerWeek)) * 100));

    return { usedPct, heldPct, freePct, generalUsedPct };
  }, [data?.active_rooms, data?.rooms_by_type, activeNormalSlots, sheetDays.length, latestSchedule]);

  if (loading || !data) {
    return (
      <div className="space-y-4">
        <div className="h-14 w-64 rounded-2xl bg-[var(--soft-card)] opacity-60" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 rounded-[22px] bg-[var(--soft-card)] opacity-60" />
          ))}
        </div>
      </div>
    );
  }

  // Next step recommendation
  const nextStep = (() => {
    if (data.scheduled_courses === 0) {
      return {
        heading: 'Upload curriculum',
        body: 'Import your courses spreadsheet to begin building the timetable.',
        cta: 'Open Courses',
        page: 'courses' as NavPage,
      };
    }
    if (tbaCoursesCount > 0) {
      return {
        heading: 'Assign teachers',
        body: `${tbaCoursesCount} of ${data.scheduled_courses} courses still show TBA. Clashes can only be checked once teachers are set.`,
        cta: 'Open Teachers',
        page: 'teachers' as NavPage,
      };
    }
    if (latestSchedule?.is_stale) {
      return {
        heading: 'Regenerate draft',
        body: latestSchedule.stale_reason || 'Sections or rooms changed after the last run.',
        cta: 'Open Generate',
        page: 'generate' as NavPage,
      };
    }
    if (data.saved_schedules_count === 0) {
      return {
        heading: 'Generate timetable',
        body: 'All inputs are ready. Run the optimizer to build clash-free sheets.',
        cta: 'Open Generate',
        page: 'generate' as NavPage,
      };
    }
    return {
      heading: 'Print or publish',
      body: 'All courses have teachers assigned and a timetable is ready to review.',
      cta: 'Open Schedules',
      page: 'schedules' as NavPage,
    };
  })();

  // Build cell map for the Year 1 preview timetable
  const cellMap = new Map<string, ScheduledSession>();
  const coveredHalf = new Set<string>();
  const firstMorningCode = activeNormalSlots.morning[0]?.code || 'M1';
  const secondMorningCode = activeNormalSlots.morning[1]?.code || 'M2';
  const firstAfternoonCode = activeNormalSlots.afternoon[0]?.code || 'A1';
  const secondAfternoonCode = activeNormalSlots.afternoon[1]?.code || 'A2';

  for (const s of sheetSessions) {
    if (s.slot_code === 'M_FULL') {
      cellMap.set(`${s.day}::${firstMorningCode}`, s);
      coveredHalf.add(`${s.day}::${secondMorningCode}`);
    } else if (s.slot_code === 'A_FULL') {
      cellMap.set(`${s.day}::${firstAfternoonCode}`, s);
      coveredHalf.add(`${s.day}::${secondAfternoonCode}`);
    } else {
      cellMap.set(`${s.day}::${s.slot_code}`, s);
    }
  }

  const allSlotsCount = activeNormalSlots.morning.length + activeNormalSlots.afternoon.length;
  const classDayProportionalSlots = [
    ...activeNormalSlots.morning,
    { code: 'LUNCH_BAR', duration_minutes: 90, half_day: 'lunch' },
    ...activeNormalSlots.afternoon,
  ];

  return (
    <div className="space-y-3.5">
      {/* Page Header */}
      <div className="no-print flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-[36px] font-bold leading-tight text-[var(--soft-ink)]">
            {t.dashboard.title}
          </h1>
          <p className="mt-0.5 text-[14px] text-[var(--soft-muted)]">{t.dashboard.subtitle}</p>
          <p className="mt-1 text-[13px] font-medium text-[var(--soft-muted)]">
            {data.academic_year}/{data.academic_year + 1} · Semester {data.semester}
            {data.active_semester_name ? ` · ${data.active_semester_name}` : ''}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => onNavigate('generate')}
            className="soft-btn-primary px-[22px] py-2.5 text-[14px]"
          >
            {t.dashboard.generateCta}
          </button>
          <button
            type="button"
            onClick={() => onNavigate('courses')}
            className="soft-btn-outline px-[22px] py-[9px] text-[14px]"
          >
            {t.dashboard.importExcelCta}
          </button>
        </div>
      </div>

      {/* 4 Stat Cards */}
      <div className="no-print grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {/* Highlight gradient card */}
        <div
          onClick={() => onNavigate('sections')}
          className="soft-highlight-card relative cursor-pointer px-[22px] py-4 transition hover:brightness-105"
        >
          <span className="inline-flex h-[30px] w-[30px] items-center justify-center rounded-full border border-white/75 text-white absolute right-[18px] top-[16px]">
            <ArrowUpRight className="h-4 w-4" />
          </span>
          <div className="pr-8 text-[14px] font-semibold text-white/95">
            {t.dashboard.sectionsCard}
          </div>
          <div className="mt-1 text-[38px] font-bold leading-[1.08] tracking-[-0.03em] tabular-nums">
            {data.active_sections}
          </div>
          <div className="mt-1 text-[12.5px] text-white/85">
            {clashCount === 0 ? '0 clashes this week' : `${clashCount} clash(es) to review`}
          </div>
        </div>

        {/* Courses */}
        <div
          onClick={() => onNavigate('courses')}
          className="soft-card relative cursor-pointer px-[22px] py-4 transition hover:bg-[var(--soft-pale)]/30"
        >
          <span className="absolute right-[18px] top-[16px] inline-flex h-[30px] w-[30px] items-center justify-center rounded-full border border-[var(--soft-ink)]/40 text-[var(--soft-ink)]">
            <ArrowUpRight className="h-4 w-4" />
          </span>
          <div className="pr-8 text-[14px] font-semibold text-[var(--soft-ink)]">
            {t.dashboard.coursesCard}
          </div>
          <div className="mt-1 text-[38px] font-bold leading-[1.08] tracking-[-0.03em] tabular-nums text-[var(--soft-ink)]">
            {data.scheduled_courses}
          </div>
          <div className="mt-1 text-[12.5px] text-[var(--soft-muted)]">
            {data.total_courses - data.scheduled_courses} rows marked none
          </div>
        </div>

        {/* Rooms */}
        <div
          onClick={() => onNavigate('rooms')}
          className="soft-card relative cursor-pointer px-[22px] py-4 transition hover:bg-[var(--soft-pale)]/30"
        >
          <span className="absolute right-[18px] top-[16px] inline-flex h-[30px] w-[30px] items-center justify-center rounded-full border border-[var(--soft-ink)]/40 text-[var(--soft-ink)]">
            <ArrowUpRight className="h-4 w-4" />
          </span>
          <div className="pr-8 text-[14px] font-semibold text-[var(--soft-ink)]">
            {t.dashboard.roomsCard}
          </div>
          <div className="mt-1 text-[38px] font-bold leading-[1.08] tracking-[-0.03em] tabular-nums text-[var(--soft-ink)]">
            {data.active_rooms}
          </div>
          <div className="mt-1 text-[12.5px] text-[var(--soft-muted)]">
            {Object.keys(data.rooms_by_type).length} room types
          </div>
        </div>

        {/* Teachers */}
        <div
          onClick={() => onNavigate('teachers')}
          className="soft-card relative cursor-pointer px-[22px] py-4 transition hover:bg-[var(--soft-pale)]/30"
        >
          <span className="absolute right-[18px] top-[16px] inline-flex h-[30px] w-[30px] items-center justify-center rounded-full border border-[var(--soft-ink)]/40 text-[var(--soft-ink)]">
            <ArrowUpRight className="h-4 w-4" />
          </span>
          <div className="pr-8 text-[14px] font-semibold text-[var(--soft-ink)]">
            {t.dashboard.teachersCard}
          </div>
          <div className="mt-1 text-[38px] font-bold leading-[1.08] tracking-[-0.03em] tabular-nums text-[var(--soft-ink)]">
            {data.total_teachers}
          </div>
          <div className="mt-1 text-[12.5px] text-[var(--soft-muted)]">
            {tbaCoursesCount > 0 ? `${tbaCoursesCount} courses still TBA` : 'All courses assigned'}
          </div>
        </div>
      </div>

      {/* Middle Row: Timetable Card (2 cols) + Room use by day (1 col) + Next step (1 col) */}
      <div className="grid gap-4 lg:grid-cols-4">
        {/* Timetable Card (always crisp white sheet inside) */}
        <div className="soft-card print-sheet lg:col-span-2 px-[22px] py-4">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            {sectionOptions.length > 1 ? (
              <select
                aria-label="Preview section"
                value={activeSection?.key || ''}
                onChange={(e) => setSelectedSectionKey(e.target.value)}
                className="cursor-pointer bg-transparent text-[17px] font-bold text-[var(--soft-ink)] focus:outline-none"
              >
                {sectionOptions.map((opt) => (
                  <option key={opt.key} value={opt.key} className="text-[#101B15]">
                    {opt.label}
                  </option>
                ))}
              </select>
            ) : (
              <h2 className="text-[17px] font-bold text-[var(--soft-ink)]">
                {activeSection ? activeSection.label : 'Year 1, Section 1'}
              </h2>
            )}

            <div className="no-print flex items-center gap-2">
              {latestSchedule && (
                <a
                  href={api.schedulePdfUrl(latestSchedule.id, 'section')}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[12px] font-semibold text-[var(--soft-muted)] hover:underline"
                >
                  PDF
                </a>
              )}
              <button
                type="button"
                onClick={() => window.print()}
                style={{
                  backgroundColor: 'var(--soft-success-bg)',
                  color: 'var(--soft-success-ink)',
                }}
                className="rounded-full px-3 py-1 text-[12px] font-bold"
              >
                {t.dashboard.printA4}
              </button>
            </div>
          </div>

          <div className="overflow-x-auto rounded-[12px] bg-white p-1 text-[#101B15]">
            <div
              style={{
                gridTemplateColumns: `64px repeat(${sheetDays.length}, minmax(0, 1fr))`,
              }}
              className="grid w-full min-w-0 gap-1 font-timetable text-[11.5px]"
            >
              {/* Header row */}
              <div className="px-1 py-1 text-[var(--soft-muted)]" />
              {sheetDays.map((d) => (
                <div key={d} className="px-1.5 py-1 font-semibold text-[#5C6B63]">
                  {DAY_SHORT[d] || d}
                </div>
              ))}

              {/* Morning rows */}
              {activeNormalSlots.morning.map((slot, idx) => (
                <React.Fragment key={slot.code}>
                  <div className="flex items-start px-1 py-1 text-[11px] font-medium leading-tight tabular-nums text-[#5C6B63]">
                    {slot.label.replace(' - ', '\n')}
                  </div>
                  {sheetDays.map((day) => {
                    const cellKey = `${day}::${slot.code}`;
                    if (coveredHalf.has(cellKey)) return null;
                    const s = cellMap.get(cellKey);
                    const isFull = s?.slot_code === 'M_FULL';
                    const bg = s ? pickCourseTint(s.course_code) : '#F4F7F5';
                    const hatch = s ? getHatchClass(s.room_type, true) : '';

                    return (
                      <div
                        key={cellKey}
                        style={{
                          backgroundColor: bg,
                          gridRow: isFull && idx === 0 ? 'span 2' : undefined,
                        }}
                        className={`${idx === 0 ? 'min-h-[46px]' : 'min-h-[38px]'} ${hatch} min-w-0 rounded-[9px] px-1.5 py-1 leading-tight text-[#101B15]`}
                      >
                        {s && (
                          <>
                            <div className="truncate text-[12.5px] font-bold">{s.course_code}</div>
                            <div className="truncate text-[10.5px] text-[#324139]">
                              Rm {s.room_name}
                            </div>
                          </>
                        )}
                      </div>
                    );
                  })}
                </React.Fragment>
              ))}

              {/* Lunch Band */}
              <div
                style={{ gridColumn: `1 / span ${sheetDays.length + 1}` }}
                className="flex h-[20px] items-center justify-center rounded-[9px] bg-[#E7F1EB] text-[11.5px] font-semibold text-[#14502F]"
              >
                Lunch
              </div>

              {/* Afternoon rows */}
              {activeNormalSlots.afternoon.map((slot, idx) => (
                <React.Fragment key={slot.code}>
                  <div className="flex items-start px-1 py-1 text-[11px] font-medium leading-tight tabular-nums text-[#5C6B63]">
                    {slot.label.replace(' - ', '\n')}
                  </div>
                  {sheetDays.map((day) => {
                    const cellKey = `${day}::${slot.code}`;
                    if (coveredHalf.has(cellKey)) return null;
                    const s = cellMap.get(cellKey);
                    const isFull = s?.slot_code === 'A_FULL';
                    const bg = s ? pickCourseTint(s.course_code) : '#F4F7F5';
                    const hatch = s ? getHatchClass(s.room_type, true) : '';

                    return (
                      <div
                        key={cellKey}
                        style={{
                          backgroundColor: bg,
                          gridRow: isFull && idx === 0 ? 'span 2' : undefined,
                        }}
                        className={`${idx === 0 ? 'min-h-[46px]' : 'min-h-[38px]'} ${hatch} min-w-0 rounded-[9px] px-1.5 py-1 leading-tight text-[#101B15]`}
                      >
                        {s && (
                          <>
                            <div className="truncate text-[12.5px] font-bold">{s.course_code}</div>
                            <div className="truncate text-[10.5px] text-[#324139]">
                              Rm {s.room_name}
                            </div>
                          </>
                        )}
                      </div>
                    );
                  })}
                </React.Fragment>
              ))}
            </div>
          </div>
        </div>

        {/* Room use by day (1 col) */}
        <div className="no-print soft-card flex flex-col justify-between px-[20px] py-4">
          <h2 className="text-[17px] font-bold text-[var(--soft-ink)]">
            {t.dashboard.roomUseByDay}
          </h2>

          <div className="mt-3 flex h-[156px] items-end justify-between gap-1.5">
            {dayBars.map((bar) => (
              <div key={bar.day} className="flex min-w-0 flex-1 flex-col items-center gap-1.5">
                <div
                  title={`${bar.label}: ${(bar.mins / 60).toFixed(1)} room-hours`}
                  style={{ height: `${Math.min(120, bar.heightPx)}px` }}
                  className={`w-7 xl:w-[32px] rounded-full transition-all ${
                    bar.styleKind === 'peak'
                      ? 'bg-[#14502F]'
                      : bar.styleKind === 'mid'
                      ? 'bg-[#8ED1AE]'
                      : 'soft-hatch-bar'
                  }`}
                />
                <span className="text-[11.5px] font-medium text-[var(--soft-muted)]">
                  {bar.label}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Next step (1 col) */}
        <div className="no-print soft-card flex flex-col justify-between px-[22px] py-4">
          <div>
            <h2 className="text-[17px] font-bold text-[var(--soft-ink)]">
              {t.dashboard.nextStep}
            </h2>
            <div className="mt-2.5 text-[22px] font-bold leading-tight text-[#196A3F] dark:text-[#8ED1AE]">
              {nextStep.heading}
            </div>
            <p className="mt-1.5 text-[13px] leading-snug text-[var(--soft-muted)]">
              {nextStep.body}
            </p>
          </div>

          <button
            type="button"
            onClick={() => onNavigate(nextStep.page)}
            className="soft-btn-primary mt-4 w-full py-3 text-[14px]"
          >
            {nextStep.cta}
          </button>
        </div>
      </div>

      {/* Bottom Row: Teacher load (2 cols) + Room hours gauge (1 col) + Class day dark card (1 col) */}
      <div className="no-print grid gap-4 lg:grid-cols-4">
        {/* Teacher load */}
        <div className="soft-card lg:col-span-2 px-[22px] py-4">
          <div className="mb-1.5 flex items-center justify-between gap-3">
            <h2 className="text-[17px] font-bold text-[var(--soft-ink)]">
              {t.dashboard.teacherLoad}
            </h2>
            <button
              type="button"
              onClick={() => onNavigate('teachers')}
              className="soft-btn-outline px-4 py-1.5 text-[12.5px]"
            >
              {t.dashboard.addTeacher}
            </button>
          </div>

          <div>
            {teachers.length === 0 ? (
              <div className="py-6 text-[13.5px] text-[var(--soft-muted)]">
                No teachers added yet.
              </div>
            ) : (
              teachers.slice(0, 3).map((teacher, idx) => {
                const uniqueCourses = Array.from(
                  new Set(teacher.assignments.map((a) => a.course_title || a.course_code))
                );
                const summary =
                  uniqueCourses.length > 0
                    ? `${uniqueCourses.slice(0, 2).join(', ')}, ${teacher.assignments.length} section(s)`
                    : 'No courses assigned yet';
                const needsReview = teacher.assignments.length === 0;

                return (
                  <div
                    key={teacher.id}
                    style={idx > 0 ? { borderTop: '1px solid var(--soft-rule)' } : undefined}
                    className="grid grid-cols-[38px_1fr_auto] items-center gap-3 py-2"
                  >
                    <div
                      style={{ backgroundColor: AVATAR_TINTS[idx % AVATAR_TINTS.length] }}
                      className="flex h-[36px] w-[36px] items-center justify-center rounded-full text-[12.5px] font-bold text-[#14502F]"
                    >
                      {getInitials(teacher.name)}
                    </div>
                    <div className="min-w-0">
                      <div className="truncate text-[14px] font-bold text-[var(--soft-ink)]">
                        {teacher.name}
                      </div>
                      <div className="truncate text-[12px] text-[var(--soft-muted)]">
                        {summary}
                      </div>
                    </div>
                    <span
                      style={
                        needsReview
                          ? {
                              backgroundColor: 'var(--soft-warn-bg)',
                              color: 'var(--soft-warn-ink)',
                            }
                          : {
                              backgroundColor: 'var(--soft-success-bg)',
                              color: 'var(--soft-success-ink)',
                            }
                      }
                      className="rounded-full px-3 py-0.5 text-[11.5px] font-bold"
                    >
                      {needsReview ? 'Review' : 'On track'}
                    </span>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Room hours Semicircle Gauge */}
        <div className="soft-card flex flex-col justify-between px-[22px] py-4">
          <h2 className="text-[17px] font-bold text-[var(--soft-ink)]">
            {t.dashboard.roomHours}
          </h2>

          <div className="relative mx-auto w-full max-w-[205px]">
            <svg viewBox="0 0 220 125" className="w-full">
              <defs>
                <pattern
                  id="soft-gauge-hatch"
                  width="6"
                  height="6"
                  patternTransform="rotate(45)"
                  patternUnits="userSpaceOnUse"
                >
                  <rect width="6" height="6" fill="#EAF2ED" />
                  <line x1="0" y1="0" x2="0" y2="6" stroke="#14502F" strokeOpacity="0.45" strokeWidth="1.5" />
                </pattern>
              </defs>
              {/* Used */}
              <path
                d="M 20 112 A 90 90 0 0 1 200 112"
                fill="none"
                stroke="#14502F"
                strokeWidth="26"
                strokeLinecap="butt"
                pathLength={100}
                strokeDasharray={`${gaugeMetrics.usedPct} 100`}
              />
              {/* Held (specialty rooms) */}
              {gaugeMetrics.heldPct > 0 && (
                <path
                  d="M 20 112 A 90 90 0 0 1 200 112"
                  fill="none"
                  stroke="#8ED1AE"
                  strokeWidth="26"
                  pathLength={100}
                  strokeDasharray={`0 ${gaugeMetrics.usedPct + 1} ${gaugeMetrics.heldPct} 100`}
                />
              )}
              {/* Free (hatched) */}
              {gaugeMetrics.freePct > 0 && (
                <path
                  d="M 20 112 A 90 90 0 0 1 200 112"
                  fill="none"
                  stroke="url(#soft-gauge-hatch)"
                  strokeWidth="26"
                  pathLength={100}
                  strokeDasharray={`0 ${Math.min(99, gaugeMetrics.usedPct + gaugeMetrics.heldPct + 2)} ${gaugeMetrics.freePct} 100`}
                />
              )}
            </svg>
            <div className="pointer-events-none absolute inset-x-0 bottom-0.5 text-center">
              <div className="text-[32px] font-extrabold leading-none tracking-[-0.03em] tabular-nums text-[var(--soft-ink)]">
                {gaugeMetrics.generalUsedPct}%
              </div>
              <div className="mt-1 text-[11px] font-medium text-[var(--soft-muted)]">
                {t.dashboard.generalRoomsUsed}
              </div>
            </div>
          </div>

          <div className="mt-1.5 flex items-center justify-center gap-4 text-[12px] text-[var(--soft-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#14502F]" />
              Used
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#8ED1AE]" />
              Held
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="soft-hatch-bar h-2.5 w-2.5 rounded-full border border-[#14502F]/30" />
              Free
            </span>
          </div>
        </div>

        {/* Dark Class day Feature Card */}
        <div className="soft-dark-feature flex flex-col justify-between px-[22px] py-4">
          <div>
            <div className="text-[14px] font-semibold text-white/90">{t.dashboard.classDay}</div>
            <div className="mt-2.5 text-[32px] font-bold leading-[1.08] tracking-[-0.03em] tabular-nums">
              08:00 to
              <br />
              17:30
            </div>
            <p className="mt-1.5 text-[12.5px] text-white/85">
              {allSlotsCount} blocks, lunch 12:00 to 13:30
            </p>
          </div>

          <div className="mt-4 flex items-center gap-1">
            {classDayProportionalSlots.map((seg, i) => (
              <span
                key={seg.code + i}
                style={{ flex: seg.duration_minutes }}
                className={`h-2.5 rounded-full ${
                  seg.half_day === 'lunch'
                    ? 'bg-white/25'
                    : seg.duration_minutes >= 120
                    ? 'bg-[#8ED1AE]'
                    : 'bg-white/80'
                }`}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
