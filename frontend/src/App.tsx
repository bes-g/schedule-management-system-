import React, { useCallback, useEffect, useState } from 'react';
import { ChangePasswordModal } from './components/ChangePasswordModal';
import { Layout, type SoftTheme } from './components/Layout';
import { api } from './lib/api';
import { CoursesPage } from './pages/CoursesPage';
import { DashboardPage } from './pages/DashboardPage';
import { FreeRoomsPage } from './pages/FreeRoomsPage';
import { GeneratePage } from './pages/GeneratePage';
import { LoginPage } from './pages/LoginPage';
import { PublicPortalPage } from './pages/PublicPortalPage';
import { RoomsPage } from './pages/RoomsPage';
import { SchedulesPage } from './pages/SchedulesPage';
import { SectionsPage } from './pages/SectionsPage';
import { SettingsPage } from './pages/SettingsPage';
import { TeachersPage } from './pages/TeachersPage';
import type { DashboardSummary, NavPage, PublishedSchedule } from './types';

export default function App() {
  const [theme, setTheme] = useState<SoftTheme>(() => {
    const saved = localStorage.getItem('cs_v2_soft_theme');
    return saved === 'dark' ? 'dark' : 'light';
  });
  const [authenticated, setAuthenticated] = useState<boolean>(false);
  const [authChecked, setAuthChecked] = useState<boolean>(false);
  const [publicPreview, setPublicPreview] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    return window.location.hash === '#view' || window.location.pathname === '/view';
  });
  const [freeRoomsPreview, setFreeRoomsPreview] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    return window.location.hash === '#free-rooms' || window.location.pathname === '/free-rooms';
  });
  const [activePage, setActivePage] = useState<NavPage>('dashboard');
  const [changePwOpen, setChangePwOpen] = useState<boolean>(false);

  useEffect(() => {
    const syncPublicHash = () => {
      const wantsView = window.location.hash === '#view' || window.location.pathname === '/view';
      setPublicPreview(wantsView);
      setFreeRoomsPreview(window.location.hash === '#free-rooms' || window.location.pathname === '/free-rooms');
    };
    window.addEventListener('hashchange', syncPublicHash);
    return () => window.removeEventListener('hashchange', syncPublicHash);
  }, []);

  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [dashboardLoading, setDashboardLoading] = useState<boolean>(false);
  const [publicSchedule, setPublicSchedule] = useState<PublishedSchedule | null>(null);
  const [publicLoading, setPublicLoading] = useState<boolean>(true);

  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-theme', theme === 'dark' ? 'soft-dark' : 'soft-light');
    if (theme === 'dark') root.classList.add('dark');
    else root.classList.remove('dark');
    localStorage.setItem('cs_v2_soft_theme', theme);
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((t) => (t === 'light' ? 'dark' : 'light'));
  }, []);

  const loadDashboard = useCallback(async () => {
    setDashboardLoading(true);
    try {
      const data = await api.getDashboard();
      setDashboard(data);
    } finally {
      setDashboardLoading(false);
    }
  }, []);

  const loadPublic = useCallback(async () => {
    setPublicLoading(true);
    try {
      const data = await api.getPublicSchedule();
      setPublicSchedule(data);
    } finally {
      setPublicLoading(false);
    }
  }, []);

  useEffect(() => {
    async function init() {
      try {
        const auth = await api.getAuthStatus();
        setAuthenticated(auth.authenticated);
        if (auth.authenticated) {
          await loadDashboard();
        }
      } catch {
        setAuthenticated(false);
      } finally {
        setAuthChecked(true);
        await loadPublic();
      }
    }
    void init();
  }, [loadDashboard, loadPublic]);

  async function handleLoginSuccess() {
    setAuthenticated(true);
    setPublicPreview(false);
    setFreeRoomsPreview(false);
    setActivePage('dashboard');
    if (window.location.hash === '#view' || window.location.hash === '#free-rooms') {
      window.history.replaceState(null, '', window.location.pathname || '/');
    }
    await loadDashboard();
  }

  async function handleLogout() {
    await api.logout();
    setAuthenticated(false);
    setDashboard(null);
    setPublicPreview(false);
    setFreeRoomsPreview(false);
    if (window.location.hash === '#view') {
      window.history.replaceState(null, '', window.location.pathname || '/');
    }
    await loadPublic();
  }

  if (!authChecked) {
    return (
      <div className="soft-shell flex min-h-screen items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-[#14502F] border-t-transparent" />
      </div>
    );
  }

  if (publicPreview) {
    return (
      <PublicPortalPage
        schedule={publicSchedule}
        loading={publicLoading}
        darkMode={theme === 'dark'}
        onToggleDark={toggleTheme}
        isAdminAuthenticated={authenticated}
        onOpenLogin={() => {
          setPublicPreview(false);
          if (window.location.hash === '#view') {
            window.history.replaceState(null, '', window.location.pathname || '/');
          }
        }}
        onBackToAdmin={() => {
          setPublicPreview(false);
          if (window.location.hash === '#view') {
            window.history.replaceState(null, '', window.location.pathname || '/');
          }
        }}
        onViewFreeRooms={() => {
          setPublicPreview(false);
          setFreeRoomsPreview(true);
          window.history.pushState(null, '', '#free-rooms');
        }}
      />
    );
  }

  if (freeRoomsPreview) {
    return (
      <FreeRoomsPage
        onBack={() => {
          setFreeRoomsPreview(false);
          if (authenticated) {
            window.history.replaceState(null, '', window.location.pathname || '/');
          } else {
            setPublicPreview(true);
            window.history.replaceState(null, '', '#view');
          }
        }}
      />
    );
  }

  if (!authenticated) {
    return (
      <LoginPage
        onSuccess={handleLoginSuccess}
        onViewFreeRooms={() => {
          setFreeRoomsPreview(true);
          window.history.pushState(null, '', '#free-rooms');
        }}
        onViewPublic={() => {
          void loadPublic();
          setPublicPreview(true);
          if (window.location.hash !== '#view') {
            window.history.pushState(null, '', '#view');
          }
        }}
      />
    );
  }

  return (
    <>
      <Layout
        activePage={activePage}
        onNavigate={setActivePage}
        theme={theme}
        onToggleTheme={toggleTheme}
        onOpenPublicPreview={() => {
          void loadPublic();
          setPublicPreview(true);
        }}
        onOpenChangePassword={() => setChangePwOpen(true)}
        onLogout={handleLogout}
        publishedScheduleId={dashboard?.published_schedule_id}
        staleCount={dashboard?.stale_schedules_count}
      >
        {activePage === 'dashboard' && (
          <DashboardPage
            data={dashboard}
            loading={dashboardLoading}
            onNavigate={setActivePage}
          />
        )}
        {activePage === 'rooms' && <RoomsPage onDataChanged={() => void loadDashboard()} />}
        {activePage === 'free-rooms' && <FreeRoomsPage />}
        {activePage === 'courses' && <CoursesPage onDataChanged={() => void loadDashboard()} />}
        {activePage === 'teachers' && <TeachersPage onDataChanged={() => void loadDashboard()} />}
        {activePage === 'sections' && (
          <SectionsPage onNavigate={setActivePage} onDataChanged={() => void loadDashboard()} />
        )}
        {activePage === 'generate' && (
          <GeneratePage
            dashboard={dashboard}
            onNavigate={setActivePage}
            onGenerated={() => {
              void loadDashboard();
              void loadPublic();
            }}
          />
        )}
        {activePage === 'schedules' && (
          <SchedulesPage
            onNavigate={setActivePage}
            onDataChanged={() => {
              void loadDashboard();
              void loadPublic();
            }}
          />
        )}
        {activePage === 'settings' && (
          <SettingsPage
            onOpenChangePassword={() => setChangePwOpen(true)}
            onDataChanged={() => void loadDashboard()}
          />
        )}
      </Layout>

      <ChangePasswordModal open={changePwOpen} onClose={() => setChangePwOpen(false)} />
    </>
  );
}
