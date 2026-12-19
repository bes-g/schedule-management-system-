"""FastAPI application entrypoint, startup initialization, and static frontend serving."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import FRONTEND_DIST_DIR, settings
from app.database import Base, SessionLocal, engine
from app.routers import announcements, audit, auth, courses, dashboard, me, public, rooms, schedules, sections, settings as settings_router, spreadsheets, teachers
from app.services.seed_service import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema and idempotent preset seed data on startup."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        f"http://localhost:{settings.PORT}",
        f"http://127.0.0.1:{settings.PORT}",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(me.router)
app.include_router(dashboard.router)
app.include_router(public.router)
app.include_router(rooms.router)
app.include_router(courses.router)
app.include_router(teachers.router)
app.include_router(sections.router)
app.include_router(settings_router.router)
app.include_router(spreadsheets.router)
app.include_router(announcements.router)
app.include_router(audit.router)
app.include_router(schedules.router)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Basic health check endpoint."""
    return {"status": "ok", "version": settings.VERSION}


if FRONTEND_DIST_DIR.exists() and (FRONTEND_DIST_DIR / "index.html").exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        """Serve built React SPA files for non-API routes."""
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = FRONTEND_DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST_DIR / "index.html")
