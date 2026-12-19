import React, { useState } from 'react';
import { Download, Upload } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { SpreadsheetImportPreview, SpreadsheetImportResult } from '../types';

type Resource = 'rooms' | 'teachers' | 'sections' | 'schedules';

export function SpreadsheetActions({
  resource,
  scheduleId,
  onImported,
}: {
  resource: Resource;
  scheduleId?: number;
  onImported?: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<SpreadsheetImportPreview | null>(null);
  const [result, setResult] = useState<SpreadsheetImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const title = resource === 'schedules' ? 'sessions' : resource;

  async function handlePreview() {
    if (!file) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setPreview(await api.previewSpreadsheetImport(resource, file, scheduleId));
    } catch (err) {
      setPreview(null);
      setError(err instanceof ApiError ? err.message : 'Could not preview spreadsheet.');
    } finally {
      setBusy(false);
    }
  }

  async function handleImport() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const imported = await api.importSpreadsheet(resource, file, scheduleId);
      setResult(imported);
      setPreview(null);
      onImported?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Spreadsheet import failed.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <a
          href={api.spreadsheetExportUrl(resource, 'xlsx', scheduleId)}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
        >
          <Download className="h-3.5 w-3.5 text-teal-600" />
          Export XLSX
        </a>
        <a
          href={api.spreadsheetExportUrl(resource, 'csv', scheduleId)}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
        >
          <Download className="h-3.5 w-3.5 text-teal-600" />
          Export CSV
        </a>
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 dark:border-indigo-500/30 dark:bg-indigo-500/15 dark:text-indigo-300">
          <Upload className="h-3.5 w-3.5" />
          Choose file
          <input
            type="file"
            accept=".csv,.xlsx"
            className="hidden"
            onChange={(event) => {
              setFile(event.target.files?.[0] || null);
              setPreview(null);
              setResult(null);
              setError(null);
            }}
          />
        </label>
        <button
          type="button"
          disabled={!file || busy}
          onClick={() => void handlePreview()}
          className="rounded-xl bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          Preview import
        </button>
        {preview && preview.valid_rows_count > 0 && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleImport()}
            className="rounded-xl bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            Import valid {title}
          </button>
        )}
        {file && <span className="text-xs text-slate-500">{file.name}</span>}
      </div>

      {error && <p role="alert" className="text-xs font-medium text-rose-600">{error}</p>}
      {preview && (
        <div className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-900">
          <p className="font-semibold text-slate-700 dark:text-slate-200">
            {preview.valid_rows_count} valid of {preview.total_rows} rows
          </p>
          {preview.errors.map((item) => (
            <p key={`${item.row_number}-${item.message}`} className="mt-1 text-rose-600">
              Row {item.row_number}: {item.message}
            </p>
          ))}
          {preview.valid_rows_count === 0 && preview.error_count === 0 && (
            <p className="mt-1 text-slate-500">The file contains no data rows.</p>
          )}
        </div>
      )}
      {result && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs dark:border-emerald-900/60 dark:bg-emerald-950/30">
          <p className="font-semibold text-emerald-800 dark:text-emerald-200">
            Import complete: {result.imported_count} added, {result.updated_count} updated, {result.skipped_count} skipped.
          </p>
          {result.errors.map((item) => (
            <p key={`${item.row_number}-${item.message}`} className="mt-1 text-rose-600">
              Row {item.row_number}: {item.message}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
