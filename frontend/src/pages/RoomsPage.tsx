import React, { useEffect, useState } from 'react';
import { HatchSwatch } from '../components/HatchSwatch';
import { SpreadsheetActions } from '../components/SpreadsheetActions';
import { api, ApiError } from '../lib/api';
import { useStrings } from '../lib/i18n';
import type { Room, RoomType } from '../types';

interface RoomsPageProps {
  onDataChanged?: () => void;
}

const FILTER_ORDER: Record<string, number> = {
  general: 1,
  drawing: 2,
  workshop: 3,
  computer: 4,
};

function sortRoomTypes(types: RoomType[]): RoomType[] {
  return [...types].sort(
    (a, b) =>
      (FILTER_ORDER[a.slug] ?? 99) - (FILTER_ORDER[b.slug] ?? 99) ||
      a.display_name.localeCompare(b.display_name)
  );
}

function formatTypeName(slug: string, types: RoomType[]): string {
  if (slug === 'general') return 'General classroom';
  if (slug === 'drawing') return 'Drawing room';
  if (slug === 'workshop') return 'Workshop';
  if (slug === 'computer') return 'Computer lab';
  const match = types.find((t) => t.slug === slug);
  return match ? match.display_name : slug;
}

function filterTabLabel(rt: RoomType): string {
  if (rt.slug === 'general') return 'General';
  if (rt.slug === 'drawing') return 'Drawing';
  if (rt.slug === 'workshop') return 'Workshop';
  if (rt.slug === 'computer') return 'Computer lab';
  return rt.display_name;
}

export function RoomsPage({ onDataChanged }: RoomsPageProps) {
  const t = useStrings('en');
  const [rooms, setRooms] = useState<Room[]>([]);
  const [roomTypes, setRoomTypes] = useState<RoomType[]>([]);
  const [loading, setLoading] = useState(true);
  const [typeFilter, setTypeFilter] = useState<string>('all');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [showAddRoom, setShowAddRoom] = useState(false);
  const [newName, setNewName] = useState('');
  const [newType, setNewType] = useState('general');
  const [newCapacity, setNewCapacity] = useState(50);

  const [showAddType, setShowAddType] = useState(false);
  const [customDisplay, setCustomDisplay] = useState('');
  const [customSlug, setCustomSlug] = useState('');

  async function load() {
    setLoading(true);
    try {
      const res = await api.getRooms();
      setRooms(res.rooms);
      setRoomTypes(res.room_types);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load rooms.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleAddRoom(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await api.createRoom({ name: newName, room_type: newType, capacity: Number(newCapacity) });
      setNewName('');
      setShowAddRoom(false);
      setNotice('Room added.');
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not add room.');
    }
  }

  async function handleAddRoomType(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const created = await api.createRoomType({
        slug: customSlug || customDisplay,
        display_name: customDisplay,
      });
      setCustomSlug('');
      setCustomDisplay('');
      setNewType(created.slug);
      setShowAddType(false);
      setNotice(`Added room type "${created.display_name}".`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not add room type.');
    }
  }

  async function handleUpdate(room: Room, patch: Partial<Room>) {
    setError(null);
    try {
      await api.updateRoom(room.id, patch);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update room.');
    }
  }

  async function handleDelete(room: Room) {
    if (!confirm(`Delete room "${room.name}"?`)) return;
    setError(null);
    try {
      await api.deleteRoom(room.id);
      setNotice(`Deleted room "${room.name}".`);
      await load();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not delete room.');
    }
  }

  async function handleResetPreset() {
    if (!confirm('Reset all rooms back to the preset department list?')) return;
    setError(null);
    try {
      const res = await api.resetRooms();
      setRooms(res.rooms);
      setRoomTypes(res.room_types);
      setNotice('Rooms reset to preset rooms.');
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Reset failed.');
    }
  }

  const orderedTypes = sortRoomTypes(roomTypes);
  const filteredRooms = rooms.filter((r) => typeFilter === 'all' || r.room_type === typeFilter);

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-[36px] font-bold leading-tight text-[var(--soft-ink)]">
            {t.rooms.title}
          </h1>
          <p className="mt-0.5 text-[14px] text-[var(--soft-muted)]">{t.rooms.subtitle}</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <SpreadsheetActions resource="rooms" onImported={() => { void load(); onDataChanged?.(); }} />
          <button
            type="button"
            onClick={handleResetPreset}
            className="soft-btn-outline px-[20px] py-[10px] text-[13.5px]"
          >
            {t.rooms.resetPreset}
          </button>
          <button
            type="button"
            onClick={() => setShowAddRoom((v) => !v)}
            className="soft-btn-primary px-[22px] py-[11px] text-[14px]"
          >
            {showAddRoom ? 'Close form' : t.rooms.addRoom}
          </button>
        </div>
      </div>

      {error && (
        <div
          style={{ backgroundColor: 'var(--soft-warn-bg)', color: 'var(--soft-warn-ink)' }}
          className="rounded-[16px] px-4 py-3 text-[13.5px] font-semibold"
        >
          {error}
        </div>
      )}
      {notice && (
        <div
          style={{ backgroundColor: 'var(--soft-success-bg)', color: 'var(--soft-success-ink)' }}
          className="rounded-[16px] px-4 py-2.5 text-[13.5px] font-semibold"
        >
          {notice}
        </div>
      )}

      {/* Inline Add Room Card */}
      {showAddRoom && (
        <form onSubmit={handleAddRoom} className="soft-card px-6 py-5">
          <div className="mb-3 text-[16px] font-bold text-[var(--soft-ink)]">Add room</div>
          <div className="grid gap-3 sm:grid-cols-4 sm:items-end">
            <div>
              <label className="mb-1 block text-[12.5px] font-medium text-[var(--soft-muted)]">
                Room name
              </label>
              <input
                type="text"
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. 340"
                className="soft-input w-full px-3 py-2 text-[14px]"
              />
            </div>
            <div>
              <label className="mb-1 block text-[12.5px] font-medium text-[var(--soft-muted)]">
                Room type
              </label>
              <select
                value={newType}
                onChange={(e) => setNewType(e.target.value)}
                className="soft-input w-full px-3 py-2 text-[14px]"
              >
                {orderedTypes.map((rt) => (
                  <option key={rt.slug} value={rt.slug}>
                    {formatTypeName(rt.slug, roomTypes)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[12.5px] font-medium text-[var(--soft-muted)]">
                Capacity
              </label>
              <input
                type="number"
                min={1}
                max={1000}
                required
                value={newCapacity}
                onChange={(e) => setNewCapacity(Number(e.target.value))}
                className="soft-input w-full px-3 py-2 text-[14px] tabular-nums"
              />
            </div>
            <div className="flex items-center gap-2.5">
              <button type="submit" className="soft-btn-primary px-5 py-2.5 text-[13.5px]">
                Save room
              </button>
              <button
                type="button"
                onClick={() => setShowAddRoom(false)}
                className="text-[13.5px] font-semibold text-[var(--soft-muted)] hover:underline"
              >
                Cancel
              </button>
            </div>
          </div>
        </form>
      )}

      {/* Filter Pills */}
      <div className="flex flex-wrap items-center gap-2.5">
        <button
          type="button"
          onClick={() => setTypeFilter('all')}
          className={`rounded-full px-[18px] py-2 text-[13.5px] font-bold transition ${
            typeFilter === 'all'
              ? 'bg-[#14502F] text-white'
              : 'border-[1.5px] border-[var(--soft-input-border)] bg-[var(--soft-card)] text-[var(--soft-ink)] hover:border-[#14502F]'
          }`}
        >
          {t.rooms.allFilter} {rooms.length}
        </button>

        {orderedTypes.map((rt) => {
          const count = rooms.filter((r) => r.room_type === rt.slug).length;
          const active = typeFilter === rt.slug;
          return (
            <button
              key={rt.slug}
              type="button"
              onClick={() => setTypeFilter(rt.slug)}
              className={`rounded-full px-[18px] py-2 text-[13.5px] font-bold transition ${
                active
                  ? 'bg-[#14502F] text-white'
                  : 'border-[1.5px] border-[var(--soft-input-border)] bg-[var(--soft-card)] text-[var(--soft-ink)] hover:border-[#14502F]'
              }`}
            >
              {filterTabLabel(rt)} {count}
            </button>
          );
        })}
      </div>

      {/* Ruled Table Card */}
      <div className="soft-card overflow-x-auto px-6 pb-3.5 pt-2">
        {loading ? (
          <div className="py-8 text-[14px] text-[var(--soft-muted)]">Loading rooms...</div>
        ) : (
          <div className="min-w-[620px]">
            {/* Header Row */}
            <div className="grid grid-cols-[130px_1fr_130px_110px_90px] items-center gap-3 py-3 text-[13.5px] font-semibold text-[var(--soft-muted)]">
              <div>{t.rooms.colRoom}</div>
              <div>{t.rooms.colType}</div>
              <div>{t.rooms.colCapacity}</div>
              <div>{t.rooms.colStatus}</div>
              <div className="text-right">&nbsp;</div>
            </div>

            {filteredRooms.length === 0 ? (
              <div
                style={{ borderTop: '1px solid var(--soft-rule)' }}
                className="py-6 text-[14px] text-[var(--soft-muted)]"
              >
                No rooms match this filter.
              </div>
            ) : (
              filteredRooms.map((room) => (
                <div
                  key={room.id}
                  style={{ borderTop: '1px solid var(--soft-rule)' }}
                  className="grid grid-cols-[130px_1fr_130px_110px_90px] items-center gap-3 py-2 text-[14.5px]"
                >
                  <div>
                    <input
                      type="text"
                      aria-label={`Room name ${room.name}`}
                      defaultValue={room.name}
                      onBlur={(e) => {
                        const val = e.target.value.trim();
                        if (val && val !== room.name) {
                          void handleUpdate(room, { name: val });
                        }
                      }}
                      className="soft-inline-input w-24 text-[15px] font-bold"
                    />
                  </div>

                  <div className="flex items-center gap-3">
                    <HatchSwatch roomType={room.room_type} />
                    <select
                      aria-label={`Room type for ${room.name}`}
                      value={room.room_type}
                      onChange={(e) => void handleUpdate(room, { room_type: e.target.value })}
                      className="soft-inline-input cursor-pointer text-[14.5px] font-medium"
                    >
                      {orderedTypes.map((rt) => (
                        <option key={rt.slug} value={rt.slug} className="text-[#101B15]">
                          {formatTypeName(rt.slug, roomTypes)}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="flex items-center gap-1 tabular-nums text-[var(--soft-ink)]">
                    <input
                      type="number"
                      aria-label={`Capacity for ${room.name}`}
                      min={1}
                      max={1000}
                      defaultValue={room.capacity}
                      onBlur={(e) => {
                        const v = Number(e.target.value);
                        if (v > 0 && v !== room.capacity) {
                          void handleUpdate(room, { capacity: v });
                        }
                      }}
                      className="soft-inline-input w-14 text-left text-[14.5px] font-medium tabular-nums"
                    />
                    <span className="text-[13.5px] text-[var(--soft-muted)]">seats</span>
                  </div>

                  <div>
                    <button
                      type="button"
                      onClick={() => void handleUpdate(room, { is_active: !room.is_active })}
                      style={
                        room.is_active
                          ? {
                              backgroundColor: 'var(--soft-success-bg)',
                              color: 'var(--soft-success-ink)',
                            }
                          : {
                              backgroundColor: 'var(--soft-page)',
                              color: 'var(--soft-muted)',
                            }
                      }
                      className="rounded-full px-3 py-1 text-[12px] font-bold"
                    >
                      {room.is_active ? t.rooms.active : t.rooms.inactive}
                    </button>
                  </div>

                  <div className="text-right">
                    <button
                      type="button"
                      onClick={() => void handleDelete(room)}
                      style={{ color: 'var(--soft-danger-ink)' }}
                      className="text-[13.5px] font-semibold hover:underline"
                    >
                      {t.rooms.deleteAction}
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Add custom room type link & form */}
      <div className="pt-1">
        <button
          type="button"
          onClick={() => setShowAddType((v) => !v)}
          className="text-[14px] font-semibold text-[#14502F] hover:underline dark:text-[#8ED1AE]"
        >
          {t.rooms.addCustomType}
        </button>

        {showAddType && (
          <form onSubmit={handleAddRoomType} className="soft-card mt-3 max-w-xl px-6 py-4">
            <div className="grid gap-3 sm:grid-cols-3 sm:items-end">
              <div>
                <label className="mb-1 block text-[12.5px] font-medium text-[var(--soft-muted)]">
                  Type name
                </label>
                <input
                  type="text"
                  required
                  value={customDisplay}
                  onChange={(e) => setCustomDisplay(e.target.value)}
                  placeholder="e.g. Robotics lab"
                  className="soft-input w-full px-3 py-2 text-[14px]"
                />
              </div>
              <div>
                <label className="mb-1 block text-[12.5px] font-medium text-[var(--soft-muted)]">
                  Short code
                </label>
                <input
                  type="text"
                  value={customSlug}
                  onChange={(e) => setCustomSlug(e.target.value)}
                  placeholder="robotics"
                  className="soft-input w-full px-3 py-2 text-[14px]"
                />
              </div>
              <div className="flex items-center gap-2.5">
                <button type="submit" className="soft-btn-primary px-4 py-2 text-[13px]">
                  Save type
                </button>
                <button
                  type="button"
                  onClick={() => setShowAddType(false)}
                  className="text-[13px] font-semibold text-[var(--soft-muted)] hover:underline"
                >
                  Cancel
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
