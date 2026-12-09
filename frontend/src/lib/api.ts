import type {
  AppUser,
  AuthStatus,
  BulkUserResult,
  Course,
  DashboardSummary,
  EctsRule,
  ExcelCommitResponse,
  ExcelPreviewResponse,
  GenerateScheduleResponse,
  PublishedSchedule,
  Room,
  RoomsListResponse,
  RoomType,
  ScheduleDetail,
  ScheduledSession,
  ScheduleSummary,
  Section,
  SemesterRecord,
  SystemSettings,
  Teacher,
  TimeSlotSummary,
} from '../types';

export type ScheduleConflict = {
  code: string;
  message: string;
};

export class ApiError extends Error {
  status: number;
  conflicts: ScheduleConflict[];
  constructor(status: number, message: string, conflicts: ScheduleConflict[] = []) {
    super(message);
    this.status = status;
    this.conflicts = conflicts;
  }
}

function readConflicts(detail: unknown): ScheduleConflict[] {
  if (!detail || typeof detail !== 'object' || !('conflicts' in detail)) return [];
  const raw = (detail as { conflicts?: unknown }).conflicts;
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((item) => {
    if (!item || typeof item !== 'object') return [];
    const code = 'code' in item ? String((item as { code?: unknown }).code ?? '') : '';
    const message = 'message' in item ? String((item as { message?: unknown }).message ?? '') : '';
    if (!code || !message) return [];
    return [{ code, message }];
  });
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const isFormData = options.body instanceof FormData;
  const headers: Record<string, string> = isFormData
    ? {}
    : { 'Content-Type': 'application/json' };

  const res = await fetch(url, {
    credentials: 'include',
    ...options,
    headers: {
      ...headers,
      ...((options.headers as Record<string, string>) || {}),
    },
  });

  if (!res.ok) {
    let detail = res.statusText || 'Request failed';
    let conflicts: ScheduleConflict[] = [];
    try {
      const body = await res.json();
      conflicts = readConflicts(body?.detail);
      if (conflicts.length) {
        detail = conflicts[0].message;
      } else if (body?.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(res.status, detail, conflicts);
  }

  return res.json() as Promise<T>;
}

export const api = {
  // Auth
  getAuthStatus: () => request<AuthStatus>('/api/auth/me'),
  login: (password: string) =>
    request<AuthStatus>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ password }),
    }),
  logout: () => request<AuthStatus>('/api/auth/logout', { method: 'POST' }),
  changePassword: (old_password: string, new_password: string) =>
    request<{ message: string }>('/api/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ old_password, new_password }),
    }),

  // Dashboard & Public
  getDashboard: () => request<DashboardSummary>('/api/dashboard'),
  getPublicSchedule: () => request<PublishedSchedule>('/api/public/schedule'),

  // Rooms
  getRooms: () => request<RoomsListResponse>('/api/rooms'),
  createRoom: (payload: { name: string; room_type: string; capacity: number; is_active?: boolean; notes?: string }) =>
    request<Room>('/api/rooms', { method: 'POST', body: JSON.stringify(payload) }),
  updateRoom: (id: number, payload: Partial<Room>) =>
    request<Room>(`/api/rooms/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteRoom: (id: number) => request<{ message: string }>(`/api/rooms/${id}`, { method: 'DELETE' }),
  resetRooms: () => request<RoomsListResponse>('/api/rooms/reset', { method: 'POST' }),
  createRoomType: (payload: { slug: string; display_name: string; description?: string; color?: string }) =>
    request<RoomType>('/api/rooms/types', { method: 'POST', body: JSON.stringify(payload) }),
  deleteRoomType: (slug: string) => request<{ message: string }>(`/api/rooms/types/${slug}`, { method: 'DELETE' }),

  // Courses & Excel
  getCourses: (params?: { year?: number; semester?: number }) => {
    const qs = new URLSearchParams();
    if (params?.year) qs.set('year', String(params.year));
    if (params?.semester) qs.set('semester', String(params.semester));
    const q = qs.toString();
    return request<Course[]>(`/api/courses${q ? `?${q}` : ''}`);
  },
  createCourse: (payload: Partial<Course>) =>
    request<Course>('/api/courses', { method: 'POST', body: JSON.stringify(payload) }),
  updateCourse: (id: number, payload: Partial<Course>) =>
    request<Course>(`/api/courses/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteCourse: (id: number) => request<{ message: string }>(`/api/courses/${id}`, { method: 'DELETE' }),
  previewExcelImport: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<ExcelPreviewResponse>('/api/courses/import/preview', { method: 'POST', body: form });
  },
  commitExcelImport: (file: File, mode: 'merge' | 'replace') => {
    const form = new FormData();
    form.append('file', file);
    form.append('mode', mode);
    return request<ExcelCommitResponse>('/api/courses/import/commit', { method: 'POST', body: form });
  },
  exportCoursesUrl: '/api/courses/export',

  // Teachers
  getTeachers: () => request<Teacher[]>('/api/teachers'),
  createTeacher: (payload: {
    name: string;
    email?: string | null;
    max_hours_per_day: number;
    availability: Record<string, string[]>;
    is_active?: boolean;
    notes?: string | null;
    assignments?: { course_id: number; section_id: number; combine_group?: string | null }[];
  }) => request<Teacher>('/api/teachers', { method: 'POST', body: JSON.stringify(payload) }),
  updateTeacher: (
    id: number,
    payload: {
      name?: string;
      email?: string | null;
      max_hours_per_day?: number;
      availability?: Record<string, string[]>;
      is_active?: boolean;
      notes?: string | null;
    }
  ) => request<Teacher>(`/api/teachers/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  replaceTeacherAssignments: (
    id: number,
    assignments: { course_id: number; section_id: number; combine_group?: string | null }[]
  ) => request<Teacher>(`/api/teachers/${id}/assignments`, { method: 'PUT', body: JSON.stringify(assignments) }),
  deleteTeacher: (id: number) => request<{ message: string }>(`/api/teachers/${id}`, { method: 'DELETE' }),

  // Sections
  getSections: () => request<Section[]>('/api/sections'),
  createSection: (payload: { year: number; name: string; stream?: string | null; student_count: number }) =>
    request<{ section: Section; stale_schedules_count: number }>('/api/sections', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateSection: (id: number, payload: Partial<Section>) =>
    request<{ section: Section; stale_schedules_count: number }>(`/api/sections/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteSection: (id: number) =>
    request<{ message: string; stale_schedules_count: number }>(`/api/sections/${id}`, { method: 'DELETE' }),
  setCombineGroup: (payload: { course_id: number; section_ids: number[]; combine_group: string | null }) =>
    request<{ message: string; stale_schedules_count: number }>('/api/sections/combine-groups', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  // Semesters
  getSemesters: () => request<SemesterRecord[]>('/api/semesters'),
  createSemester: (payload: {
    name: string;
    academic_year: number;
    term: number;
    start_date?: string | null;
    end_date?: string | null;
  }) => request<SemesterRecord>('/api/semesters', { method: 'POST', body: JSON.stringify(payload) }),
  updateSemester: (
    id: number,
    payload: {
      name?: string;
      academic_year?: number;
      term?: number;
      start_date?: string | null;
      end_date?: string | null;
    }
  ) => request<SemesterRecord>(`/api/semesters/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  activateSemester: (id: number) =>
    request<SemesterRecord>(`/api/semesters/${id}/activate`, { method: 'POST' }),

  // Settings
  getSettings: () => request<SystemSettings>('/api/settings'),
  updateGeneralSettings: (payload: {
    working_days: string[];
    lunch_window: { start: string; end: string; label?: string };
    academic_year: number;
    semester: number;
    auto_combine_sections: boolean;
    setup_completed?: boolean;
  }) => request<SystemSettings>('/api/settings/general', { method: 'PUT', body: JSON.stringify(payload) }),
  updateEctsMapping: (mapping: Record<string, EctsRule>) =>
    request<SystemSettings>('/api/settings/ects', { method: 'PUT', body: JSON.stringify(mapping) }),
  createTimeSlot: (payload: {
    code: string;
    label: string;
    half_day: 'morning' | 'afternoon';
    start_time: string;
    end_time: string;
    is_extended_exception: boolean;
    is_active?: boolean;
    sort_order?: number;
  }) => request<TimeSlotSummary>('/api/settings/slots', { method: 'POST', body: JSON.stringify(payload) }),
  updateTimeSlot: (id: number, payload: Partial<TimeSlotSummary>) =>
    request<TimeSlotSummary>(`/api/settings/slots/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteTimeSlot: (id: number) => request<{ message: string }>(`/api/settings/slots/${id}`, { method: 'DELETE' }),
  resetSettingsDefaults: () => request<SystemSettings>('/api/settings/slots/reset', { method: 'POST' }),

  // Users
  getUsers: () => request<AppUser[]>('/api/users'),
  inviteUser: (payload: { name: string; email: string; role: 'teacher' | 'student' }) =>
    request<AppUser>('/api/users', { method: 'POST', body: JSON.stringify(payload) }),
  bulkCreateStudents: (csv: string) =>
    request<BulkUserResult>('/api/users/bulk', { method: 'POST', body: JSON.stringify({ csv }) }),
  resetUserPassword: (id: number) =>
    request<{ password: string }>(`/api/users/${id}/reset-password`, { method: 'POST' }),

  // Schedules & Optimizer
  getSchedules: () => request<ScheduleSummary[]>('/api/schedules'),
  getScheduleDetail: (id: number) => request<ScheduleDetail>(`/api/schedules/${id}`),
  generateSchedule: (payload: {
    academic_year: number;
    semester: number;
    name?: string;
    auto_combine_sections?: boolean;
    allow_global_extended?: boolean;
    publish?: boolean;
    lock_from_schedule_id?: number | null;
  }) => request<GenerateScheduleResponse>('/api/schedules/generate', { method: 'POST', body: JSON.stringify(payload) }),
  createDraftSchedule: (payload: { name: string; academic_year: number; semester: number }) =>
    request<ScheduleSummary>('/api/schedules', { method: 'POST', body: JSON.stringify(payload) }),
  publishSchedule: (id: number) => request<{ message: string }>(`/api/schedules/${id}/publish`, { method: 'POST' }),
  unpublishSchedule: (id: number) =>
    request<{ message: string }>(`/api/schedules/${id}/unpublish`, { method: 'POST' }),
  moveOrLockSession: (
    scheduleId: number,
    sessionId: number,
    payload: { day: string; slot_id: number; room_id?: number | null; is_locked?: boolean }
  ) =>
    request<ScheduledSession>(`/api/schedules/${scheduleId}/sessions/${sessionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteSchedule: (id: number) => request<{ message: string }>(`/api/schedules/${id}`, { method: 'DELETE' }),
  schedulePdfUrl: (id: number, view: 'section' | 'teacher' | 'room') => `/api/schedules/${id}/pdf?view=${view}`,
};
