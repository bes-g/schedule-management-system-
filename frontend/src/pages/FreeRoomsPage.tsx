import React, { useEffect, useState } from 'react';
import { ArrowLeft, RefreshCw } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { FreeRoomsResponse } from '../types';

interface FreeRoomsPageProps {
  onBack?: () => void;
}

const DAYS = [
  ['mon', 'Monday'],
  ['tue', 'Tuesday'],
  ['wed', 'Wednesday'],
  ['thu', 'Thursday'],
  ['fri', 'Friday'],
  ['sat', 'Saturday'],
  ['sun', 'Sunday'],
];

export function FreeRoomsPage({ onBack }: FreeRoomsPageProps) {
  const [day, setDay] = useState('');
  const [time, setTime] = useState('');
  const [availability, setAvailability] = useState<FreeRoomsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load(params: { day?: string; time?: string } = {}) {
    setLoading(true);
    setError(null);
    try {
      const result = await api.getFreeRooms(params);
      setAvailability(result);
      setDay((value) => value || result.day);
      setTime((value) => value || result.time);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load free rooms.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    void load({ day, time });
  }

  return (
    <div className="soft-shell min-h-screen p-4 sm:p-8">
      <div className="mx-auto max-w-5xl space-y-5">
        <header className="flex items-center justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-[#14502F] dark:text-[#9DE8BE]">Staff room availability</p>
            <h1 className="mt-1 text-3xl font-bold text-[var(--soft-ink)]">Free rooms</h1>
          </div>
          {onBack && (
            <button type="button" onClick={onBack} className="soft-btn-outline inline-flex items-center gap-2 px-4 py-2">
              <ArrowLeft className="h-4 w-4" />
              Back
            </button>
          )}
        </header>

        <form onSubmit={handleSubmit} className="soft-card flex flex-wrap items-end gap-3 p-5">
          <label className="flex min-w-[170px] flex-1 flex-col gap-1 text-sm font-semibold text-[var(--soft-ink)]">
            Day
            <select
              value={day}
              onChange={(event) => setDay(event.target.value)}
              className="soft-input px-3 py-2"
              required
            >
              {DAYS.map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="flex min-w-[140px] flex-1 flex-col gap-1 text-sm font-semibold text-[var(--soft-ink)]">
            Time
            <input
              type="time"
              value={time}
              onChange={(event) => setTime(event.target.value)}
              className="soft-input px-3 py-2"
              required
            />
          </label>
          <button type="submit" disabled={loading} className="soft-btn-primary inline-flex items-center gap-2 px-5 py-2.5">
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            Check availability
          </button>
        </form>

        {error && (
          <div role="alert" className="rounded-2xl bg-[var(--soft-warn-bg)] px-4 py-3 text-sm text-[var(--soft-warn-ink)]">
            {error}
          </div>
        )}
        {availability && !availability.is_working_day && (
          <div role="status" className="rounded-2xl bg-[var(--soft-warn-bg)] px-4 py-3 text-sm text-[var(--soft-warn-ink)]">
            {availability.message} Showing availability for {availability.time} anyway.
          </div>
        )}

        <section className="soft-card overflow-hidden">
          <div className="border-b border-[var(--soft-rule)] px-5 py-4">
            <h2 className="font-bold text-[var(--soft-ink)]">
              Available at {availability?.time ?? time} on {DAYS.find(([value]) => value === (availability?.day ?? day))?.[1] ?? day}
            </h2>
          </div>
          {loading ? (
            <p className="px-5 py-8 text-sm text-[var(--soft-muted)]">Checking room availability…</p>
          ) : availability?.rooms.length ? (
            <ul className="divide-y divide-[var(--soft-rule)]">
              {availability.rooms.map((room) => (
                <li key={room.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-4">
                  <span className="font-bold text-[var(--soft-ink)]">{room.name}</span>
                  <span className="text-sm text-[var(--soft-muted)]">
                    {room.room_type} · {room.capacity} seats
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="px-5 py-8 text-sm text-[var(--soft-muted)]">No rooms are free at this time.</p>
          )}
        </section>
      </div>
    </div>
  );
}
