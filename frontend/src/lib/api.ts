import type {
  AuthStatus,
  ChangeRequestType,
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
  ScheduleSnapshot,
  ScheduleSuggestion,
  Section,
  Announcement,
  AuditLog,
  SpreadsheetImportPreview,
  SpreadsheetImportResult,
  SystemSettings,
  Teacher,
  TeacherChangeRequest,
  TeacherWeek,
  TimeSlotSummary,
} from '../types';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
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
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(res.status, detail);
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
  loginTeacher: (teacher_name: string, password: string) =>
    request<AuthStatus>('/api/auth/teacher-login', {
      method: 'POST',
      body: JSON.stringify({ teacher_name, password }),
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
  getAnnouncements: () => request<Announcement[]>('/api/announcements'),
  getMineAnnouncements: (params?: { year?: number; section_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.year) qs.set('year', String(params.year));
    if (params?.section_id) qs.set('section_id', String(params.section_id));
    const query = qs.toString();
    return request<Announcement[]>(`/api/announcements/mine${query ? `?${query}` : ''}`);
  },
  createAnnouncement: (payload: {
    title: string;
    body: string;
    audience: Announcement['audience'];
    year?: number;
    section_id?: number;
  }) =>
    request<Announcement>('/api/announcements', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteAnnouncement: (id: number) =>
    request<{ message: string }>(`/api/announcements/${id}`, { method: 'DELETE' }),
  getAuditLogs: (entityType?: string) => {
    const qs = entityType ? `?entity_type=${encodeURIComponent(entityType)}` : '';
    return request<AuditLog[]>(`/api/audit${qs}`);
  },
  getTeacherWeek: () => request<TeacherWeek>('/api/me/week'),
  getSessionSuggestions: (sessionId: number) =>
    request<ScheduleSuggestion[]>(`/api/me/sessions/${sessionId}/suggestions`),
  getTeacherAvailability: () => request<Record<string, string[]>>('/api/me/availability'),
  setTeacherAvailability: (availability: Record<string, string[]>) =>
    request<Record<string, string[]>>('/api/me/availability', {
      method: 'PUT',
      body: JSON.stringify(availability),
    }),
  getChangeRequests: () => request<TeacherChangeRequest[]>('/api/me/change-requests'),
  createChangeRequest: (payload: {
    session_id: number;
    request_type: ChangeRequestType;
    reason: string;
    target_day?: string;
    target_time_slot_id?: number;
    target_room_id?: number;
  }) =>
    request<TeacherChangeRequest>('/api/me/change-requests', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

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

  previewSpreadsheetImport: (resource: 'rooms' | 'teachers' | 'sections' | 'schedules', file: File, scheduleId?: number) => {
    const form = new FormData();
    form.append('file', file);
    const base = resource === 'schedules' ? `/api/schedules/${scheduleId}` : `/api/${resource}`;
    return request<SpreadsheetImportPreview>(`${base}/import/preview`, { method: 'POST', body: form });
  },
  importSpreadsheet: (resource: 'rooms' | 'teachers' | 'sections' | 'schedules', file: File, scheduleId?: number) => {
    const form = new FormData();
    form.append('file', file);
    const base = resource === 'schedules' ? `/api/schedules/${scheduleId}` : `/api/${resource}`;
    return request<SpreadsheetImportResult>(`${base}/import`, { method: 'POST', body: form });
  },
  spreadsheetExportUrl: (resource: 'rooms' | 'teachers' | 'sections' | 'schedules', format: 'xlsx' | 'csv', scheduleId?: number) => {
    const base = resource === 'schedules' ? `/api/schedules/${scheduleId}` : `/api/${resource}`;
    return `${base}/export?format=${format}`;
  },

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
  setTeacherPassword: (id: number, password: string) =>
    request<{ message: string }>(`/api/teachers/${id}/password`, {
      method: 'PUT',
      body: JSON.stringify({ password }),
    }),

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
  publishSchedule: (id: number) => request<{ message: string }>(`/api/schedules/${id}/publish`, { method: 'POST' }),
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
  getScheduleSnapshots: (id: number) =>
    request<ScheduleSnapshot[]>(`/api/schedules/${id}/snapshots`),
  restoreScheduleSnapshot: (scheduleId: number, snapshotId: number, confirm = false) =>
    request<{ message: string }>(`/api/schedules/${scheduleId}/snapshots/${snapshotId}/restore`, {
      method: 'POST',
      body: JSON.stringify({ confirm }),
    }),
  schedulePdfUrl: (
    id: number,
    view: 'section' | 'teacher' | 'room',
    entityId?: number
  ) => {
    const params = new URLSearchParams({ view });
    if (entityId) params.set(`${view}_id`, String(entityId));
    return `/api/schedules/${id}/pdf?${params.toString()}`;
  },
};
