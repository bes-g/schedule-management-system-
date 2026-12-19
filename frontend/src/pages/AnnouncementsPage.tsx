import React, { useEffect, useState } from 'react';
import { Megaphone, Plus, Trash2 } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { Announcement, Section } from '../types';

export function AnnouncementsPage() {
  const [items, setItems] = useState<Announcement[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [audience, setAudience] = useState<Announcement['audience']>('everyone');
  const [year, setYear] = useState(1);
  const [sectionId, setSectionId] = useState<number>(0);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function load() {
    try {
      const [announcements, sectionRows] = await Promise.all([
        api.getAnnouncements(),
        api.getSections(),
      ]);
      setItems(announcements);
      setSections(sectionRows);
      if (!sectionId && sectionRows.length) setSectionId(sectionRows[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load announcements.');
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await api.createAnnouncement({
        title,
        body,
        audience,
        ...(audience === 'year' ? { year } : {}),
        ...(audience === 'section' ? { section_id: sectionId } : {}),
      });
      setTitle('');
      setBody('');
      setNotice('Announcement posted.');
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not post announcement.');
    }
  }

  async function handleDelete(item: Announcement) {
    if (!confirm(`Delete announcement "${item.title}"?`)) return;
    setError(null);
    try {
      await api.deleteAnnouncement(item.id);
      setNotice('Announcement deleted.');
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not delete announcement.');
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Announcements</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Post department messages to everyone or a chosen role, year, section, or public portal audience.
        </p>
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

      <form onSubmit={handleCreate} className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
          <Plus className="h-4 w-4 text-indigo-500" />
          New announcement
        </h2>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <input
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            required
            maxLength={160}
            placeholder="Title"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <select
            value={audience}
            onChange={(event) => setAudience(event.target.value as Announcement['audience'])}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="everyone">Everyone</option>
            <option value="public">Public portal only</option>
            <option value="admin">Admin only</option>
            <option value="teacher">Teachers</option>
            <option value="year">A year</option>
            <option value="section">A section</option>
          </select>
          {audience === 'year' && (
            <select
              value={year}
              onChange={(event) => setYear(Number(event.target.value))}
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              {[1, 2, 3, 4, 5, 6, 7].map((item) => (
                <option key={item} value={item}>Year {item}</option>
              ))}
            </select>
          )}
          {audience === 'section' && (
            <select
              value={sectionId}
              onChange={(event) => setSectionId(Number(event.target.value))}
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              {sections.map((item) => (
                <option key={item.id} value={item.id}>
                  Year {item.year} — Section {item.name}
                </option>
              ))}
            </select>
          )}
          <textarea
            value={body}
            onChange={(event) => setBody(event.target.value)}
            required
            maxLength={5000}
            rows={4}
            placeholder="Message"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm md:col-span-2 dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <button type="submit" className="mt-3 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500">
          Post announcement
        </button>
      </form>

      <div className="space-y-3">
        {items.map((item) => (
          <article key={item.id} className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <Megaphone className="h-4 w-4 text-indigo-500" />
                  <h2 className="text-sm font-bold text-slate-900 dark:text-white">{item.title}</h2>
                </div>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Audience: {item.audience}
                  {item.audience_year ? ` • Year ${item.audience_year}` : ''}
                  {item.audience_section_id ? ` • Section id ${item.audience_section_id}` : ''}
                </p>
              </div>
              <button
                type="button"
                onClick={() => void handleDelete(item)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/30"
                title="Delete announcement"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-3 whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-300">{item.body}</p>
          </article>
        ))}
        {items.length === 0 && (
          <div className="rounded-2xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700">
            No announcements yet.
          </div>
        )}
      </div>
    </div>
  );
}
