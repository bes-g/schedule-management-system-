export type NavPage =
  | 'dashboard'
  | 'rooms'
  | 'courses'
  | 'teachers'
  | 'sections'
  | 'generate'
  | 'schedules'
  | 'announcements'
  | 'audit'
  | 'settings';

export interface AuthStatus {
  authenticated: boolean;
  username: string | null;
  role?: 'admin' | 'teacher' | null;
}

export type ChangeRequestType = 'reschedule' | 'swap_room' | 'cancel' | 'makeup';

export interface TeacherChangeRequest {
  id: number;
  teacher_id: number;
  session_id: number;
  request_type: ChangeRequestType;
  reason: string;
  target_day: string | null;
  target_time_slot_id: number | null;
  target_room_id: number | null;
  status: string;
  created_at: string;
}

export interface TeacherWeek extends PublishedSchedule {
  rooms: Room[];
}

export interface ScheduleSuggestion {
  day: string;
  slot_id: number;
  slot_code: string;
  slot_label: string;
  room_id: number;
  room_name: string;
}

export interface TimeSlotSummary {
  id: number;
  code: string;
  label: string;
  half_day: 'morning' | 'afternoon' | string;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  is_extended_exception: boolean;
  is_active: boolean;
  sort_order?: number;
}

export interface EctsRule {
  weekly_hours: number;
  blocks: string[];
}

export interface DashboardSummary {
  total_rooms: number;
  active_rooms: number;
  rooms_by_type: Record<string, number>;
  total_courses: number;
  scheduled_courses: number;
  total_teachers: number;
  active_sections: number;
  total_students: number;
  saved_schedules_count: number;
  stale_schedules_count?: number;
  published_schedule_id: number | null;
  academic_year: number;
  semester: number;
  working_days: string[];
  ects_mapping: Record<string, EctsRule>;
  time_slots: TimeSlotSummary[];
  setup_completed: boolean;
}

export interface RoomType {
  id: number;
  slug: string;
  display_name: string;
  description: string | null;
  color: string;
  is_preset: boolean;
}

export interface Room {
  id: number;
  name: string;
  room_type: string;
  capacity: number;
  is_active: boolean;
  is_preset: boolean;
  notes: string | null;
}

export interface Announcement {
  id: number;
  title: string;
  body: string;
  audience: 'everyone' | 'public' | 'admin' | 'teacher' | 'year' | 'section';
  audience_year: number | null;
  audience_section_id: number | null;
  created_at: string;
}

export interface AuditLog {
  id: number;
  actor_name: string;
  action: string;
  entity_type: string;
  entity_id: string;
  summary: string;
  created_at: string;
}

export interface RoomsListResponse {
  rooms: Room[];
  room_types: RoomType[];
}

export interface CourseAssignmentBrief {
  id: number;
  section_id: number;
  section_name: string;
  teacher_id: number | null;
  teacher_name: string | null;
  combine_group: string | null;
}

export interface Course {
  id: number;
  year: number;
  semester: number;
  code: string;
  title: string;
  ects: number;
  required_room_type: string;
  elective_stream: string | null;
  allow_extended_block: boolean;
  color: string;
  is_active: boolean;
  notes: string | null;
  assignments: CourseAssignmentBrief[];
}

export interface ImportIssue {
  row_number: number;
  severity: 'error' | 'warning' | string;
  field: string;
  message: string;
}

export interface PreviewCourseRow {
  row_number: number;
  year: number;
  semester: number;
  elective_stream: string | null;
  code: string;
  title: string;
  ects: number;
  required_room_type: string;
  teacher_name: string | null;
  color: string;
}

export interface ExcelPreviewResponse {
  total_non_empty_rows: number;
  valid_rows_count: number;
  error_count: number;
  warning_count: number;
  issues: ImportIssue[];
  rows: PreviewCourseRow[];
}

export interface ExcelCommitResponse {
  mode: string;
  imported_count: number;
  updated_count: number;
  skipped_count: number;
  created_teachers: string[];
  warnings: ImportIssue[];
}

export interface SpreadsheetImportPreview {
  total_rows: number;
  valid_rows_count: number;
  error_count: number;
  errors: { row_number: number; message: string }[];
  rows: Record<string, unknown>[];
}

export interface SpreadsheetImportResult {
  total_rows: number;
  imported_count: number;
  updated_count: number;
  skipped_count: number;
  error_count: number;
  errors: { row_number: number; message: string }[];
}

export interface TeacherAssignment {
  id: number;
  course_id: number;
  course_code: string;
  course_title: string;
  year: number;
  semester: number;
  section_id: number;
  section_name: string;
  combine_group: string | null;
}

export interface Teacher {
  id: number;
  name: string;
  email: string | null;
  max_hours_per_day: number;
  availability: Record<string, string[]>;
  is_preset: boolean;
  is_active: boolean;
  notes: string | null;
  assignments: TeacherAssignment[];
}

export interface Section {
  id: number;
  year: number;
  name: string;
  stream: string | null;
  student_count: number;
  is_active: boolean;
  sort_order: number;
}

export interface SystemSettings {
  working_days: string[];
  lunch_window: { start: string; end: string; label?: string };
  ects_mapping: Record<string, EctsRule>;
  academic_year: number;
  semester: number;
  auto_combine_sections: boolean;
  setup_completed: boolean;
  time_slots: TimeSlotSummary[];
}

export interface ScheduledSession {
  id: number;
  course_id?: number | null;
  teacher_id?: number | null;
  room_id?: number | null;
  time_slot_id?: number | null;
  day: string;
  slot_code: string;
  slot_label: string;
  start_time: string;
  end_time: string;
  course_code: string;
  course_title: string;
  course_color: string;
  room_name: string;
  room_type: string;
  teacher_name: string;
  year: number;
  section_label: string;
  student_count: number;
  is_locked: boolean;
  sections?: string[];
}

export interface ScheduleSummary {
  id: number;
  name: string;
  academic_year: number;
  semester: number;
  status: 'draft' | 'published' | string;
  is_stale: boolean;
  stale_reason: string | null;
  solver_status: string;
  solver_time_ms: number;
  session_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface ScheduleDetail extends ScheduleSummary {
  working_days: string[];
  lunch_window: { start?: string; end?: string; label?: string };
  time_slots: TimeSlotSummary[];
  sessions: ScheduledSession[];
}

export interface ScheduleSnapshot {
  id: number;
  label: string;
  created_at: string | null;
}

export interface DiagnosticIssue {
  category: string;
  message: string;
  suggestion: string;
}

export interface GenerateScheduleResponse {
  success: boolean;
  schedule_id?: number;
  solver_status: string;
  solver_time_ms: number;
  issues?: DiagnosticIssue[];
  warnings?: string[];
  summary?: Record<string, unknown>;
  schedule?: ScheduleDetail;
}

export interface PublishedSchedule {
  found: boolean;
  schedule_id?: number | null;
  name?: string | null;
  academic_year?: number | null;
  semester?: number | null;
  updated_at?: string | null;
  working_days: string[];
  time_slots: TimeSlotSummary[];
  lunch_window: { start?: string; end?: string; label?: string };
  sessions: ScheduledSession[];
}
