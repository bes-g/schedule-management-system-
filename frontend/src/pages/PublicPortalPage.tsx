import React from 'react';
import { Building2, CalendarRange, Clock, Lock, Moon, Sparkles, Sun } from 'lucide-react';
import { TimetableGrid } from '../components/TimetableGrid';
import type { PublishedSchedule } from '../types';

interface PublicPortalPageProps {
  schedule: PublishedSchedule | null;
  loading: boolean;
  darkMode: boolean;
  onToggleDark: () => void;
  isAdminAuthenticated: boolean;
  onOpenLogin: () => void;
  onBackToAdmin: () => void;
  onViewFreeRooms: () => void;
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

export function PublicPortalPage({
  schedule,
  loading,
  darkMode,
  onToggleDark,
  isAdminAuthenticated,
  onOpenLogin,
  onBackToAdmin,
  onViewFreeRooms,
}: PublicPortalPageProps) {
  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950">
      <header className="no-print border-b border-slate-200/80 bg-white/90 backdrop-blur-md dark:border-slate-800 dark:bg-slate-900/90">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-sm">
              <CalendarRange className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-slate-900 sm:text-base dark:text-white">
                Engineering Department Timetable
              </h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Read-only published schedule portal for students & staff
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onViewFreeRooms}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              <Building2 className="h-3.5 w-3.5" />
              <span>Free rooms</span>
            </button>
            <button
              type="button"
              onClick={onToggleDark}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              {darkMode ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5 text-slate-500" />}
              <span className="hidden sm:inline">{darkMode ? 'Light' : 'Dark'}</span>
            </button>

            {isAdminAuthenticated ? (
              <button
                type="button"
                onClick={onBackToAdmin}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>Admin Workspace</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onOpenLogin}
                className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500"
              >
                <Lock className="h-3.5 w-3.5" />
                <span>Admin Login</span>
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl p-4 sm:p-6 lg:p-8">
        {loading ? (
          <div className="h-64 animate-pulse rounded-2xl bg-slate-200/70 dark:bg-slate-800/70" />
        ) : !schedule?.found ? (
          <div className="mx-auto mt-6 max-w-2xl rounded-3xl border border-slate-200/80 bg-white p-8 text-center shadow-card dark:border-slate-800 dark:bg-slate-900">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-400">
              <CalendarRange className="h-7 w-7" />
            </div>
            <h2 className="mt-4 text-xl font-bold tracking-tight text-slate-900 dark:text-white">
              No Published Timetable Yet
            </h2>
            <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
              Once an administrator generates and publishes a schedule for the semester, students and instructors can
              view and print section, teacher, and room timetables right here.
            </p>

            <div className="mt-6 rounded-2xl border border-slate-200/70 bg-slate-50/70 p-4 text-left dark:border-slate-800 dark:bg-slate-950/60">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <Clock className="h-3.5 w-3.5 text-indigo-500" />
                <span>Configured Department Schedule Grid</span>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {(schedule?.working_days || ['mon', 'tue', 'wed', 'thu', 'fri']).map((d) => (
                  <span
                    key={d}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                  >
                    {DAY_NAMES[d] || d}
                  </span>
                ))}
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                {(schedule?.time_slots || [])
                  .filter((s) => !s.is_extended_exception)
                  .map((s) => (
                    <div
                      key={s.id}
                      className="flex items-center justify-between rounded-lg bg-white px-3 py-1.5 text-xs text-slate-600 shadow-2xs dark:bg-slate-800 dark:text-slate-300"
                    >
                      <span className="font-medium capitalize">{s.half_day}</span>
                      <span className="font-mono text-[11px]">{s.label}</span>
                    </div>
                  ))}
              </div>
            </div>

            {!isAdminAuthenticated && (
              <button
                type="button"
                onClick={onOpenLogin}
                className="mt-6 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-500"
              >
                <Lock className="h-4 w-4" />
                <span>Sign In as Admin</span>
              </button>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            <div className="no-print rounded-2xl border border-slate-200/80 bg-white px-5 py-4 shadow-card dark:border-slate-800 dark:bg-slate-900">
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                {schedule.name} ({schedule.academic_year}/{Number(schedule.academic_year) + 1} • Semester {schedule.semester})
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Read-only view • Switch between Year & Section, Teacher, Room, or Course tabs, or print on A4 landscape.
              </p>
            </div>

            <TimetableGrid
              title={schedule.name || 'Published Timetable'}
              academicYear={schedule.academic_year}
              semester={schedule.semester}
              workingDays={schedule.working_days}
              lunchWindow={schedule.lunch_window}
              timeSlots={schedule.time_slots}
              sessions={schedule.sessions}
              editable={false}
            />
          </div>
        )}
      </main>
    </div>
  );
}
