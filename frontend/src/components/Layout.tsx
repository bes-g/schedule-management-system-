import React, { useEffect, useMemo, useState } from 'react';
import {
  Bell,
  BookOpen,
  Building2,
  CalendarCheck2,
  GraduationCap,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Megaphone,
  History,
  Search,
  Settings,
  Sparkles,
  Sun,
  Users,
  X,
} from 'lucide-react';
import { api } from '../lib/api';
import { useStrings } from '../lib/i18n';
import type { Announcement, Course, NavPage, Room, Teacher } from '../types';

export type SoftTheme = 'light' | 'dark';

interface LayoutProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  theme: SoftTheme;
  onToggleTheme: () => void;
  onOpenPublicPreview: () => void;
  onOpenChangePassword: () => void;
  onLogout: () => void;
  publishedScheduleId?: number | null;
  staleCount?: number;
  children: React.ReactNode;
}

const MENU_ITEMS: {
  id: NavPage;
  labelKey: 'dashboard' | 'rooms' | 'courses' | 'teachers' | 'sections' | 'generate' | 'schedules';
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { id: 'dashboard', labelKey: 'dashboard', icon: LayoutDashboard },
  { id: 'rooms', labelKey: 'rooms', icon: Building2 },
  { id: 'courses', labelKey: 'courses', icon: BookOpen },
  { id: 'teachers', labelKey: 'teachers', icon: Users },
  { id: 'sections', labelKey: 'sections', icon: GraduationCap },
  { id: 'generate', labelKey: 'generate', icon: Sparkles },
  { id: 'schedules', labelKey: 'schedules', icon: CalendarCheck2 },
];

export function Layout({
  activePage,
  onNavigate,
  theme,
  onToggleTheme,
  onOpenPublicPreview,
  onOpenChangePassword,
  onLogout,
  publishedScheduleId,
  staleCount = 0,
  children,
}: LayoutProps) {
  const t = useStrings('en');
  const [mobileOpen, setMobileOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchFocus, setSearchFocus] = useState(false);

  const [courses, setCourses] = useState<Course[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [latestScheduleId, setLatestScheduleId] = useState<number | null>(null);
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);

  useEffect(() => {
    let active = true;
    async function loadQuickSearch() {
      try {
        const [cRes, rRes, tRes, sRes, announcementRes] = await Promise.all([
          api.getCourses(),
          api.getRooms(),
          api.getTeachers(),
          api.getSchedules(),
          api.getMineAnnouncements(),
        ]);
        if (!active) return;
        setCourses(cRes);
        setRooms(rRes.rooms);
        setTeachers(tRes);
        setLatestScheduleId(publishedScheduleId ?? sRes[0]?.id ?? null);
        setAnnouncements(announcementRes);
      } catch {
        // non-blocking search preload
      }
    }
    void loadQuickSearch();
    return () => {
      active = false;
    };
  }, [publishedScheduleId]);

  const searchHits = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    const results: { label: string; meta: string; page: NavPage }[] = [];
    for (const r of rooms) {
      if (r.name.toLowerCase().includes(q) || r.room_type.toLowerCase().includes(q)) {
        results.push({ label: `Room ${r.name}`, meta: `${r.room_type}, ${r.capacity} seats`, page: 'rooms' });
      }
    }
    for (const c of courses) {
      if (c.code.toLowerCase().includes(q) || c.title.toLowerCase().includes(q)) {
        results.push({ label: `${c.code} — ${c.title}`, meta: `Year ${c.year}, Sem ${c.semester}`, page: 'courses' });
      }
    }
    for (const teacher of teachers) {
      if (teacher.name.toLowerCase().includes(q)) {
        results.push({ label: teacher.name, meta: `Teacher, ${teacher.assignments.length} assignments`, page: 'teachers' });
      }
    }
    return results.slice(0, 8);
  }, [searchQuery, rooms, courses, teachers]);

  const pdfHref = latestScheduleId ? api.schedulePdfUrl(latestScheduleId, 'section') : null;

  const sidebarContent = (
    <div className="flex h-full flex-col px-4 py-[22px]">
      {/* Brand with clean ring mark */}
      <div className="flex items-center gap-2.5 px-1.5 pb-[26px]">
        <svg width="34" height="34" viewBox="0 0 34 34" fill="none" aria-hidden="true" className="shrink-0">
          <circle cx="17" cy="17" r="14.5" stroke="#14502F" strokeWidth="3" />
          <circle cx="17" cy="17" r="7" fill="#2C8A5B" />
        </svg>
        <span className="text-[19px] font-bold tracking-[-0.02em] text-[var(--soft-ink)]">
          {t.appName}
        </span>
      </div>

      {/* Menu Group */}
      <div className="mb-1.5 px-3.5 text-[13px] font-medium text-[var(--soft-muted)]">
        {t.menuGroup}
      </div>
      <nav aria-label="Menu navigation" className="flex flex-col gap-0.5">
        {MENU_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onNavigate(item.id);
                setMobileOpen(false);
              }}
              style={
                active
                  ? {
                      backgroundColor: 'var(--soft-pale)',
                      color: theme === 'light' ? '#14502F' : '#EFF5F1',
                      boxShadow: 'inset 3px 0 0 #14502F',
                    }
                  : undefined
              }
              className={`flex w-full items-center gap-2.5 rounded-[12px] px-3.5 py-2.5 text-left text-[14.5px] font-semibold transition ${
                active
                  ? ''
                  : 'text-[var(--soft-muted)] hover:bg-[var(--soft-pale)]/50 hover:text-[var(--soft-ink)]'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{t.nav[item.labelKey]}</span>
            </button>
          );
        })}
      </nav>

      {/* General Group */}
      <div className="mb-1.5 mt-[18px] px-3.5 text-[13px] font-medium text-[var(--soft-muted)]">
        {t.generalGroup}
      </div>
      <div className="flex flex-col gap-0.5">
        <button
          type="button"
          onClick={() => {
            onNavigate('audit');
            setMobileOpen(false);
          }}
          style={
            activePage === 'audit'
              ? {
                  backgroundColor: 'var(--soft-pale)',
                  color: theme === 'light' ? '#14502F' : '#EFF5F1',
                  boxShadow: 'inset 3px 0 0 #14502F',
                }
              : undefined
          }
          className={`flex w-full items-center gap-2.5 rounded-[12px] px-3.5 py-2.5 text-left text-[14.5px] font-semibold transition ${
            activePage === 'audit'
              ? ''
              : 'text-[var(--soft-muted)] hover:bg-[var(--soft-pale)]/50 hover:text-[var(--soft-ink)]'
          }`}
        >
          <History className="h-4 w-4 shrink-0" />
          <span>Audit Log</span>
        </button>
        <button
          type="button"
          onClick={() => {
            onNavigate('announcements');
            setMobileOpen(false);
          }}
          style={
            activePage === 'announcements'
              ? {
                  backgroundColor: 'var(--soft-pale)',
                  color: theme === 'light' ? '#14502F' : '#EFF5F1',
                  boxShadow: 'inset 3px 0 0 #14502F',
                }
              : undefined
          }
          className={`flex w-full items-center gap-2.5 rounded-[12px] px-3.5 py-2.5 text-left text-[14.5px] font-semibold transition ${
            activePage === 'announcements'
              ? ''
              : 'text-[var(--soft-muted)] hover:bg-[var(--soft-pale)]/50 hover:text-[var(--soft-ink)]'
          }`}
        >
          <Megaphone className="h-4 w-4 shrink-0" />
          <span>Announcements</span>
        </button>
        <button
          type="button"
          onClick={() => {
            onNavigate('settings');
            setMobileOpen(false);
          }}
          style={
            activePage === 'settings'
              ? {
                  backgroundColor: 'var(--soft-pale)',
                  color: theme === 'light' ? '#14502F' : '#EFF5F1',
                  boxShadow: 'inset 3px 0 0 #14502F',
                }
              : undefined
          }
          className={`flex w-full items-center gap-2.5 rounded-[12px] px-3.5 py-2.5 text-left text-[14.5px] font-semibold transition ${
            activePage === 'settings'
              ? ''
              : 'text-[var(--soft-muted)] hover:bg-[var(--soft-pale)]/50 hover:text-[var(--soft-ink)]'
          }`}
        >
          <Settings className="h-4 w-4 shrink-0" />
          <span>{t.nav.settings}</span>
        </button>

        <button
          type="button"
          onClick={() => setHelpOpen(true)}
          className="flex w-full items-center gap-2.5 rounded-[12px] px-3.5 py-2.5 text-left text-[14.5px] font-semibold text-[var(--soft-muted)] transition hover:bg-[var(--soft-pale)]/50 hover:text-[var(--soft-ink)]"
        >
          <HelpCircle className="h-4 w-4 shrink-0" />
          <span>{t.nav.help}</span>
        </button>

        <button
          type="button"
          onClick={onLogout}
          style={{ color: 'var(--soft-danger-ink)' }}
          className="flex w-full items-center gap-2.5 rounded-[12px] px-3.5 py-2.5 text-left text-[14.5px] font-semibold transition hover:bg-[var(--soft-pale)]/40"
        >
          <LogOut className="h-4 w-4 shrink-0" />
          <span>{t.nav.signOut}</span>
        </button>
      </div>

      {/* Bottom Green Gradient Promo Card */}
      <div className="soft-promo-card mt-auto p-[18px]">
        <div className="text-[16px] font-bold leading-snug">{t.promo.title}</div>
        <p className="mt-1 text-[13px] leading-snug text-white/85">{t.promo.subtitle}</p>
        {pdfHref ? (
          <a
            href={pdfHref}
            target="_blank"
            rel="noreferrer"
            className="mt-3.5 block w-full rounded-full bg-white py-2.5 text-center text-[13.5px] font-bold text-[#14502F] transition hover:bg-[#E7F1EB]"
          >
            {t.promo.cta}
          </a>
        ) : (
          <button
            type="button"
            onClick={() => onNavigate('schedules')}
            className="mt-3.5 block w-full rounded-full bg-white py-2.5 text-center text-[13.5px] font-bold text-[#14502F] transition hover:bg-[#E7F1EB]"
          >
            {t.promo.cta}
          </button>
        )}
      </div>
    </div>
  );

  return (
    <div className="soft-shell flex min-h-screen gap-4 p-3 sm:p-4">
      {/* Desktop Sidebar Card */}
      <aside className="no-print soft-card hidden w-[230px] shrink-0 lg:block">
        <div className="sticky top-4 h-[calc(100vh-32px)] overflow-y-auto">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="no-print fixed inset-0 z-40 flex lg:hidden">
          <div className="fixed inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <div className="soft-card relative z-10 m-3 h-[calc(100vh-24px)] w-[248px] overflow-y-auto shadow-lg">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="absolute right-3 top-4 p-1.5 text-[var(--soft-muted)]"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main Rounded Panel */}
      <div className="soft-main flex min-w-0 flex-1 flex-col gap-4 p-4 sm:p-5 lg:px-6 lg:py-5">
        {/* Top Bar */}
        <header className="no-print flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="soft-card inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <div className="relative w-full max-w-[340px]">
              <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--soft-muted)]" />
              <input
                type="text"
                value={searchQuery}
                onFocus={() => setSearchFocus(true)}
                onBlur={() => setTimeout(() => setSearchFocus(false), 180)}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={t.topbar.searchPlaceholder}
                className="soft-card w-full rounded-full py-[11px] pl-10 pr-5 text-[14px] text-[var(--soft-ink)] placeholder:text-[var(--soft-muted)] focus:outline-none focus:ring-2 focus:ring-[#14502F]"
              />
              {searchFocus && searchHits.length > 0 && (
                <div className="soft-card absolute left-0 right-0 top-[48px] z-30 border border-[var(--soft-rule)] p-2 shadow-lg">
                  {searchHits.map((hit, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onMouseDown={() => {
                        onNavigate(hit.page);
                        setSearchQuery('');
                      }}
                      className="flex w-full items-center justify-between rounded-[12px] px-3 py-2 text-left text-[13px] hover:bg-[var(--soft-pale)]"
                    >
                      <span className="truncate font-semibold text-[var(--soft-ink)]">{hit.label}</span>
                      <span className="ml-2 shrink-0 text-[12px] text-[var(--soft-muted)]">{hit.meta}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3.5">
            <button
              type="button"
              onClick={onOpenPublicPreview}
              className="hidden text-[13.5px] font-semibold text-[#14502F] hover:underline dark:text-[#9DE8BE] sm:inline"
            >
              {t.nav.studentView}
            </button>

            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={theme === 'light' ? 'Switch to dark green theme' : 'Switch to light soft theme'}
              className="soft-card inline-flex h-10 w-10 items-center justify-center rounded-full text-[#14502F] transition hover:bg-[var(--soft-pale)] dark:text-[#9DE8BE]"
            >
              {theme === 'light' ? <Moon className="h-[18px] w-[18px]" /> : <Sun className="h-[18px] w-[18px]" />}
            </button>

            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                aria-label="Notifications"
                className="soft-card relative inline-flex h-10 w-10 items-center justify-center rounded-full text-[#14502F] transition hover:bg-[var(--soft-pale)] dark:text-[#9DE8BE]"
              >
                <Bell className="h-[18px] w-[18px]" />
                {staleCount > 0 && (
                  <span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-[#B3402F]" />
                )}
              </button>
              {notifOpen && (
                <div className="soft-card absolute right-0 top-12 z-30 w-64 border border-[var(--soft-rule)] p-3.5 text-[13px] shadow-lg">
                  <div className="font-bold text-[var(--soft-ink)]">Status</div>
                  <p className="mt-1 text-[var(--soft-muted)]">
                    {staleCount > 0
                      ? `${staleCount} saved schedule(s) need regeneration after recent changes.`
                      : 'All loaded data and schedules are up to date.'}
                  </p>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={onOpenChangePassword}
              className="flex items-center gap-2.5 rounded-full py-0.5 pr-1 text-left transition hover:opacity-90"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#D9EEDF] text-[14px] font-extrabold text-[#14502F]">
                A
              </span>
              <span className="hidden leading-tight sm:block">
                <span className="block text-[14px] font-bold text-[var(--soft-ink)]">{t.topbar.adminName}</span>
                <span className="block text-[12px] text-[var(--soft-muted)]">{t.topbar.adminRole}</span>
              </span>
            </button>
          </div>
        </header>

        {announcements.length > 0 && (
          <div className="no-print space-y-2">
            {announcements.slice(0, 3).map((item) => (
              <div
                key={item.id}
                className="rounded-[16px] border border-indigo-200 bg-indigo-50 px-4 py-3 text-[13.5px] text-indigo-900 dark:border-indigo-500/30 dark:bg-indigo-500/15 dark:text-indigo-200"
              >
                <strong>{item.title}</strong>
                {item.body ? <span className="ml-2">{item.body}</span> : null}
              </div>
            ))}
          </div>
        )}

        {/* Page Content */}
        <main className="flex-1">{children}</main>
      </div>

      {/* Help Modal */}
      {helpOpen && (
        <div className="no-print fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="soft-card w-full max-w-md border border-[var(--soft-rule)] p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-[20px] font-bold text-[var(--soft-ink)]">Quick workflow</h2>
              <button
                type="button"
                onClick={() => setHelpOpen(false)}
                className="rounded-full p-1 text-[var(--soft-muted)] hover:bg-[var(--soft-pale)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <ol className="mt-4 space-y-2.5 text-[14px] text-[var(--soft-muted)]">
              <li>1. Upload or verify curriculum in <strong className="text-[var(--soft-ink)]">Courses</strong>.</li>
              <li>2. Confirm capacities and specialized types in <strong className="text-[var(--soft-ink)]">Rooms</strong>.</li>
              <li>3. Set instructor availability and assignments in <strong className="text-[var(--soft-ink)]">Teachers</strong>.</li>
              <li>4. Confirm student counts per year in <strong className="text-[var(--soft-ink)]">Sections</strong>.</li>
              <li>5. Run <strong className="text-[var(--soft-ink)]">Generate</strong> and print A4 sheets from <strong className="text-[var(--soft-ink)]">Schedules</strong>.</li>
            </ol>
            <div className="mt-5 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => {
                  setHelpOpen(false);
                  onOpenPublicPreview();
                }}
                className="soft-btn-outline px-4 py-2 text-[13px]"
              >
                Open student view
              </button>
              <button
                type="button"
                onClick={() => setHelpOpen(false)}
                className="soft-btn-primary px-5 py-2 text-[13px]"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
