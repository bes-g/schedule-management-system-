import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Edit3,
  FileSpreadsheet,
  Plus,
  Search,
  Trash2,
  Upload,
  X,
  XCircle,
} from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { Course, ExcelPreviewResponse, RoomType } from '../types';

export function CoursesPage({ onDataChanged }: { onDataChanged?: () => void }) {
  const [courses, setCourses] = useState<Course[]>([]);
  const [roomTypes, setRoomTypes] = useState<RoomType[]>([]);
  const [loading, setLoading] = useState(true);
  const [yearFilter, setYearFilter] = useState<string>('all');
  const [semFilter, setSemFilter] = useState<string>('all');
  const [search, setSearch] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Excel upload modal state
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ExcelPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [committing, setCommitting] = useState(false);

  // Edit / Add Course Modal
  const [editing, setEditing] = useState<Partial<Course> | null>(null);

  async function load() {
    setLoading(true);
    try {
      const [cData, rData] = await Promise.all([api.getCourses(), api.getRooms()]);
      setCourses(cData);
      setRoomTypes(rData.room_types);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load curriculum.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleFileSelected(file: File | null) {
    if (!file) return;
    setUploadFile(file);
    setError(null);
    setNotice(null);
    setPreviewLoading(true);
    try {
      const res = await api.previewExcelImport(file);
      setPreview(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not parse Excel workbook.');
      setPreview(null);
    } finally {
      setPreviewLoading(false);
    }
  }

  async function handleCommitImport(mode: 'merge' | 'replace') {
    if (!uploadFile) return;
    if (mode === 'replace' && !confirm('Replace ALL existing courses with this spreadsheet?')) return;
    setCommitting(true);
    setError(null);
    try {
      const res = await api.commitExcelImport(uploadFile, mode);
      setNotice(
        `Excel ${res.mode} complete: ${res.imported_count} added, ${res.updated_count} updated` +
          (res.created_teachers.length ? `, created teachers: ${res.created_teachers.join(', ')}` : '')
      );
      setPreview(null);
      setUploadFile(null);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Excel import failed.');
    } finally {
      setCommitting(false);
    }
  }

  async function handleSaveCourse(e: React.FormEvent) {
    e.preventDefault();
    if (!editing) return;
    setError(null);
    try {
      if (editing.id) {
        await api.updateCourse(editing.id, editing);
        setNotice(`Updated ${editing.code}.`);
      } else {
        await api.createCourse(editing);
        setNotice(`Added ${editing.code}.`);
      }
      setEditing(null);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save course.');
    }
  }

  async function handleDeleteCourse(course: Course) {
    if (!confirm(`Delete course '${course.code} — ${course.title}'?`)) return;
    try {
      await api.deleteCourse(course.id);
      setNotice(`Deleted ${course.code}.`);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to delete course.');
    }
  }

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return courses.filter((c) => {
      if (yearFilter !== 'all' && String(c.year) !== yearFilter) return false;
      if (semFilter !== 'all' && String(c.semester) !== semFilter) return false;
      if (
        q &&
        !c.code.toLowerCase().includes(q) &&
        !c.title.toLowerCase().includes(q) &&
        !(c.elective_stream || '').toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [courses, yearFilter, semFilter, search]);

  const roomTypeOptions = ['general', 'drawing', 'workshop', 'computer', 'none', ...roomTypes.map((r) => r.slug)].filter(
    (v, i, a) => a.indexOf(v) === i
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Curriculum & Excel Import
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Upload Excel curriculum files with preview validation, export current courses, or adjust single courses.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={api.exportCoursesUrl}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <Download className="h-3.5 w-3.5 text-teal-600" />
            <span>Download Excel (.xlsx)</span>
          </a>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-500">
            <Upload className="h-3.5 w-3.5" />
            <span>Upload Excel</span>
            <input
              type="file"
              accept=".xlsx,.xlsm"
              className="hidden"
              onChange={(e) => void handleFileSelected(e.target.files?.[0] || null)}
            />
          </label>

          <button
            type="button"
            onClick={() =>
              setEditing({
                year: 2,
                semester: 2,
                code: '',
                title: '',
                ects: 5,
                required_room_type: 'general',
                elective_stream: '',
                allow_extended_block: false,
                is_active: true,
              })
            }
            className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3.5 py-2 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100 dark:border-indigo-500/30 dark:bg-indigo-500/15 dark:text-indigo-300"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Add Course</span>
          </button>
        </div>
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

      {/* Excel Preview Panel */}
      {(previewLoading || preview) && (
        <div className="rounded-2xl border border-indigo-200 bg-white p-5 shadow-elevated dark:border-indigo-500/40 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3 dark:border-slate-800">
            <div className="flex items-center gap-2.5">
              <FileSpreadsheet className="h-5 w-5 text-indigo-600" />
              <div>
                <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                  Excel Import Preview: {uploadFile?.name}
                </h2>
                {preview && (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {preview.valid_rows_count} valid rows out of {preview.total_non_empty_rows} •{' '}
                    <span className={preview.error_count > 0 ? 'font-semibold text-rose-600' : 'text-emerald-600'}>
                      {preview.error_count} error(s)
                    </span>{' '}
                    • <span className="text-amber-600">{preview.warning_count} warning(s)</span>
                  </p>
                )}
              </div>
            </div>

            {preview && (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={preview.error_count > 0 || committing}
                  onClick={() => void handleCommitImport('merge')}
                  className="rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
                >
                  Import (Merge)
                </button>
                <button
                  type="button"
                  disabled={preview.error_count > 0 || committing}
                  onClick={() => void handleCommitImport('replace')}
                  className="rounded-xl border border-rose-300 bg-rose-50 px-3.5 py-1.5 text-xs font-semibold text-rose-700 transition hover:bg-rose-100 disabled:opacity-50 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-300"
                >
                  Import (Replace All)
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPreview(null);
                    setUploadFile(null);
                  }}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            )}
          </div>

          {previewLoading ? (
            <div className="py-6 text-center text-xs text-slate-500">Validating spreadsheet rows...</div>
          ) : (
            preview && (
              <div className="mt-4 space-y-4">
                {preview.issues.length > 0 && (
                  <div className="max-h-48 space-y-1.5 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950">
                    {preview.issues.map((iss, idx) => (
                      <div
                        key={idx}
                        className={`flex items-start gap-2 ${
                          iss.severity === 'error'
                            ? 'text-rose-600 dark:text-rose-400'
                            : 'text-amber-700 dark:text-amber-400'
                        }`}
                      >
                        {iss.severity === 'error' ? (
                          <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        ) : (
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        )}
                        <span>
                          <strong>Row {iss.row_number}</strong> ({iss.field}): {iss.message}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {preview.error_count === 0 && (
                  <div className="flex items-center gap-2 text-xs font-medium text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>All {preview.valid_rows_count} rows passed validation and are ready to import.</span>
                  </div>
                )}

                <div className="max-h-60 overflow-auto rounded-xl border border-slate-200 dark:border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                      <tr>
                        <th className="px-3 py-2">Y/S</th>
                        <th className="px-3 py-2">Code</th>
                        <th className="px-3 py-2">Title</th>
                        <th className="px-3 py-2">ECTS</th>
                        <th className="px-3 py-2">Room Type</th>
                        <th className="px-3 py-2">Stream</th>
                        <th className="px-3 py-2">Teacher</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {preview.rows.slice(0, 40).map((r) => (
                        <tr key={r.row_number}>
                          <td className="px-3 py-1.5 font-medium">
                            Y{r.year} S{r.semester}
                          </td>
                          <td className="px-3 py-1.5 font-semibold">{r.code}</td>
                          <td className="px-3 py-1.5">{r.title}</td>
                          <td className="px-3 py-1.5 tabular-nums">{r.ects}</td>
                          <td className="px-3 py-1.5 capitalize">{r.required_room_type}</td>
                          <td className="px-3 py-1.5 capitalize">{r.elective_stream || '—'}</td>
                          <td className="px-3 py-1.5">{r.teacher_name || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )
          )}
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200/80 bg-white p-3.5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <div className="relative min-w-[200px] flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by code, title, or stream..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50 py-1.5 pl-9 pr-3 text-xs outline-none focus:border-indigo-500 focus:bg-white dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <select
          value={yearFilter}
          onChange={(e) => setYearFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="all">All Years</option>
          {[1, 2, 3, 4, 5].map((y) => (
            <option key={y} value={String(y)}>
              Year {y}
            </option>
          ))}
        </select>
        <select
          value={semFilter}
          onChange={(e) => setSemFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="all">All Semesters</option>
          <option value="1">Semester 1</option>
          <option value="2">Semester 2</option>
        </select>
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
          Showing {filtered.length} of {courses.length}
        </span>
      </div>

      {/* Courses Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-card dark:border-slate-800 dark:bg-slate-900">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading courses...</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3 font-semibold">Term</th>
                  <th className="px-4 py-3 font-semibold">Course</th>
                  <th className="px-4 py-3 font-semibold">ECTS</th>
                  <th className="px-4 py-3 font-semibold">Room Type</th>
                  <th className="px-4 py-3 font-semibold">4h Block</th>
                  <th className="px-4 py-3 font-semibold">Teachers</th>
                  <th className="px-4 py-3 text-right font-semibold">Edit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {filtered.map((c) => {
                  const teacherNames = Array.from(
                    new Set(c.assignments.map((a) => a.teacher_name).filter(Boolean))
                  );
                  return (
                    <tr key={c.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="whitespace-nowrap px-4 py-2.5 text-xs font-semibold text-slate-600 dark:text-slate-300">
                        Y{c.year} • S{c.semester}
                        {c.elective_stream && (
                          <div className="text-[10px] font-medium capitalize text-indigo-600 dark:text-indigo-400">
                            {c.elective_stream}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-2">
                          <span
                            className="h-3 w-3 shrink-0 rounded-full"
                            style={{ backgroundColor: c.color }}
                          />
                          <div>
                            <div className="font-semibold text-slate-900 dark:text-white">{c.title}</div>
                            <div className="text-xs text-slate-500 dark:text-slate-400">{c.code}</div>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-2.5 font-semibold tabular-nums">{c.ects}</td>
                      <td className="px-4 py-2.5">
                        <span
                          className={`rounded-md px-2 py-0.5 text-[11px] font-semibold capitalize ${
                            c.required_room_type === 'none'
                              ? 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'
                              : 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300'
                          }`}
                        >
                          {c.required_room_type === 'none' ? 'Not Scheduled (none)' : c.required_room_type}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">
                        <button
                          type="button"
                          onClick={async () => {
                            await api.updateCourse(c.id, { allow_extended_block: !c.allow_extended_block });
                            await load();
                          }}
                          className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                            c.allow_extended_block
                              ? 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300'
                              : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'
                          }`}
                        >
                          {c.allow_extended_block ? '4h Opt-In' : 'Normal (1.5-3h)'}
                        </button>
                      </td>
                      <td className="px-4 py-2.5 text-xs text-slate-600 dark:text-slate-300">
                        {teacherNames.length > 0 ? teacherNames.join(', ') : <span className="text-slate-400">TBA</span>}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => setEditing(c)}
                          className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-indigo-600 dark:hover:bg-slate-800"
                        >
                          <Edit3 className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDeleteCourse(c)}
                          className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/30"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Course Add/Edit Modal */}
      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-elevated dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900 dark:text-white">
                {editing.id ? `Edit Course: ${editing.code}` : 'Add Course'}
              </h3>
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSaveCourse} className="mt-4 grid gap-3 text-xs sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">Course Code</label>
                <input
                  type="text"
                  required
                  value={editing.code || ''}
                  onChange={(e) => setEditing({ ...editing, code: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">ECTS</label>
                <input
                  type="number"
                  min={1}
                  max={40}
                  required
                  value={editing.ects || 5}
                  onChange={(e) => setEditing({ ...editing, ects: Number(e.target.value) })}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">Course Title</label>
                <input
                  type="text"
                  required
                  value={editing.title || ''}
                  onChange={(e) => setEditing({ ...editing, title: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">Year</label>
                <input
                  type="number"
                  min={1}
                  max={7}
                  required
                  value={editing.year || 1}
                  onChange={(e) => setEditing({ ...editing, year: Number(e.target.value) })}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">Semester</label>
                <select
                  value={editing.semester || 1}
                  onChange={(e) => setEditing({ ...editing, semester: Number(e.target.value) })}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value={1}>Semester 1</option>
                  <option value={2}>Semester 2</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">Required Room Type</label>
                <select
                  value={editing.required_room_type || 'general'}
                  onChange={(e) => setEditing({ ...editing, required_room_type: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm capitalize dark:border-slate-700 dark:bg-slate-950"
                >
                  {roomTypeOptions.map((rt) => (
                    <option key={rt} value={rt}>
                      {rt}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-600 dark:text-slate-300">Elective Stream (optional)</label>
                <input
                  type="text"
                  value={editing.elective_stream || ''}
                  onChange={(e) => setEditing({ ...editing, elective_stream: e.target.value })}
                  placeholder="e.g. thermal, design"
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div className="flex items-center gap-4 pt-1 sm:col-span-2">
                <label className="inline-flex items-center gap-2 font-medium text-slate-700 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={Boolean(editing.allow_extended_block)}
                    onChange={(e) => setEditing({ ...editing, allow_extended_block: e.target.checked })}
                  />
                  <span>Allow 4-hour whole morning/afternoon block exception</span>
                </label>
              </div>

              <div className="flex justify-end gap-2 pt-3 sm:col-span-2">
                <button
                  type="button"
                  onClick={() => setEditing(null)}
                  className="rounded-xl border border-slate-200 px-4 py-2 font-medium text-slate-600 dark:border-slate-700 dark:text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-500"
                >
                  Save Course
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
