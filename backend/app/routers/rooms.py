"""Rooms and custom room-type management endpoints."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, Room, RoomType
from app.schemas import (
    RoomCreate,
    RoomOut,
    RoomsListResponse,
    RoomTypeCreate,
    RoomTypeOut,
    RoomUpdate,
)
from app.security import require_admin
from app.services.schedule_state import mark_schedules_stale
from app.services.audit_service import record_audit
from app.services.seed_service import reset_rooms_to_preset

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


def _normalize_slug(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", raw.strip().lower()).strip("-")
    if not slug:
        raise HTTPException(status_code=400, detail="Invalid room type identifier.")
    return slug


def ensure_room_type(db: Session, slug_raw: str) -> str:
    """Ensure a room type slug exists in room_types, creating a custom entry if new."""
    slug = _normalize_slug(slug_raw)
    if slug == "none":
        return "none"
    existing = db.scalar(select(RoomType).where(RoomType.slug == slug))
    if not existing:
        db.add(
            RoomType(
                slug=slug,
                display_name=slug_raw.strip().title(),
                description="Custom room type",
                color="#7c3aed",
                is_preset=False,
            )
        )
        db.flush()
    return slug


@router.get("", response_model=RoomsListResponse)
def list_rooms(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RoomsListResponse:
    """Return all rooms and available room types."""
    rooms = db.scalars(select(Room).order_by(Room.room_type, Room.name)).all()
    room_types = db.scalars(select(RoomType).order_by(RoomType.is_preset.desc(), RoomType.display_name)).all()
    return RoomsListResponse(
        rooms=[
            RoomOut(
                id=r.id,
                name=r.name,
                room_type=r.room_type,
                capacity=r.capacity,
                is_active=r.is_active,
                is_preset=r.is_preset,
                notes=r.notes,
            )
            for r in rooms
        ],
        room_types=[
            RoomTypeOut(
                id=rt.id,
                slug=rt.slug,
                display_name=rt.display_name,
                description=rt.description,
                color=rt.color,
                is_preset=rt.is_preset,
            )
            for rt in room_types
        ],
    )


@router.post("/types", response_model=RoomTypeOut, status_code=status.HTTP_201_CREATED)
def create_room_type(
    payload: RoomTypeCreate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RoomTypeOut:
    """Create a custom room type."""
    slug = _normalize_slug(payload.slug)
    if slug == "none" or db.scalar(select(RoomType).where(RoomType.slug == slug)):
        raise HTTPException(status_code=409, detail=f"Room type '{slug}' already exists.")
    rt = RoomType(
        slug=slug,
        display_name=payload.display_name.strip(),
        description=payload.description,
        color=payload.color,
        is_preset=False,
    )
    db.add(rt)
    db.commit()
    db.refresh(rt)
    return RoomTypeOut(
        id=rt.id,
        slug=rt.slug,
        display_name=rt.display_name,
        description=rt.description,
        color=rt.color,
        is_preset=rt.is_preset,
    )


@router.delete("/types/{slug}")
def delete_room_type(
    slug: str,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a non-preset custom room type if no rooms use it."""
    rt = db.scalar(select(RoomType).where(RoomType.slug == slug))
    if not rt:
        raise HTTPException(status_code=404, detail="Room type not found.")
    if rt.is_preset:
        raise HTTPException(status_code=400, detail="Preset room types cannot be deleted.")
    in_use = db.scalar(select(Room.id).where(Room.room_type == slug).limit(1))
    if in_use:
        raise HTTPException(status_code=400, detail="Reassign or delete rooms using this type first.")
    db.delete(rt)
    db.commit()
    return {"message": f"Deleted room type '{slug}'."}


@router.post("", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
def create_room(
    payload: RoomCreate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RoomOut:
    """Create a new room and register its room type if custom."""
    name = payload.name.strip()
    if db.scalar(select(Room).where(Room.name == name)):
        raise HTTPException(status_code=409, detail=f"Room '{name}' already exists.")
    rtype = ensure_room_type(db, payload.room_type)
    room = Room(
        name=name,
        room_type=rtype,
        capacity=payload.capacity,
        is_active=payload.is_active,
        is_preset=False,
        notes=payload.notes,
    )
    db.add(room)
    db.flush()
    record_audit(db, _admin.username, "create", "room", room.id, f"Created room '{name}'.")
    mark_schedules_stale(db, f"Room '{name}' added.")
    db.commit()
    db.refresh(room)
    return RoomOut(
        id=room.id,
        name=room.name,
        room_type=room.room_type,
        capacity=room.capacity,
        is_active=room.is_active,
        is_preset=room.is_preset,
        notes=room.notes,
    )


@router.patch("/{room_id}", response_model=RoomOut)
def update_room(
    room_id: int,
    payload: RoomUpdate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RoomOut:
    """Edit room properties, capacity, type, or active status."""
    room = db.get(Room, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")
    if payload.name is not None:
        new_name = payload.name.strip()
        dup = db.scalar(select(Room).where(Room.name == new_name, Room.id != room_id))
        if dup:
            raise HTTPException(status_code=409, detail=f"Room '{new_name}' already exists.")
        room.name = new_name
    if payload.room_type is not None:
        room.room_type = ensure_room_type(db, payload.room_type)
    if payload.capacity is not None:
        room.capacity = payload.capacity
    if payload.is_active is not None:
        room.is_active = payload.is_active
    if payload.notes is not None:
        room.notes = payload.notes
    record_audit(db, _admin.username, "update", "room", room.id, f"Updated room '{room.name}'.")
    mark_schedules_stale(db, f"Room '{room.name}' updated.")
    db.commit()
    db.refresh(room)
    return RoomOut(
        id=room.id,
        name=room.name,
        room_type=room.room_type,
        capacity=room.capacity,
        is_active=room.is_active,
        is_preset=room.is_preset,
        notes=room.notes,
    )


@router.delete("/{room_id}")
def delete_room(
    room_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a room without corrupting saved schedule snapshots."""
    room = db.get(Room, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")
    name = room.name
    db.delete(room)
    record_audit(db, _admin.username, "delete", "room", room.id, f"Deleted room '{name}'.")
    mark_schedules_stale(db, f"Room '{name}' deleted.")
    db.commit()
    return {"message": f"Room '{name}' deleted."}


@router.post("/reset", response_model=RoomsListResponse)
def reset_rooms(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RoomsListResponse:
    """Reset all rooms to the engineering department preset catalog."""
    reset_rooms_to_preset(db)
    mark_schedules_stale(db, "Rooms reset to preset catalog.")
    db.commit()
    return list_rooms(_admin=_admin, db=db)
