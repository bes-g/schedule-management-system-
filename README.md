# Schedule Management System

A departmental class scheduler for an engineering faculty. An admin maintains rooms, curriculum, teachers, and sections, then generates a clash-free weekly timetable. Students and staff can open the published timetable without logging in, print it on A4 landscape, or download a PDF.

This is one application, version **2.0.0**. `backend` is the FastAPI server. `frontend` is the React app.

## Current stage

**Usable local product for one department admin.** The admin workspace, constraint solver, Excel curriculum import, public portal, browser print, and PDF export are implemented and covered by backend tests. The app is built to run on one machine, bound to `127.0.0.1`, with a single admin account and a SQLite file.

What is in place today:

- Startup creates the SQLite schema and seeds preset data once: 79 courses from `subjects.xlsx`, 11 rooms, 4 room types, 6 time slots, 18 sections (Years 1–5), and the three teachers named in the spreadsheet (`Mr. English`, `Mr. Plilosopher`, `Mr. Architect`).
- The 2019/2020 Semester 2 timetable in `backend/data/2019-2.json` is imported as a **draft reference** schedule (`solver_status = LEGACY_IMPORT`). It is not published, so the public portal stays empty until an admin publishes a schedule.
- Generating Semester 2 with the seeded data produces a clash-free timetable (tests require more than 30 placed sessions). Year 1 general courses such as `Math1042` are combined across sections when the headcount fits a room (38 + 38 = 76, which fits an 80-seat room). A computer-lab course such as `MEng2091` stays split because 76 students exceed Lab-6 (capacity 45).
- Only one schedule can be `published` at a time. Publishing another schedule returns the previous one to `draft`.
- A built frontend is already in `frontend/dist`, so the FastAPI process can serve the UI after Python dependencies are installed. A Python virtualenv is not stored in the repo and must be created locally. Development bytecode in the tree was produced with **Python 3.14**.

What is still open:

- **One admin, local trust model.** Login is a single `admin` user with a scrypt password and an HMAC-signed cookie (12-hour lifetime). The default password is `admin123` and the default signing secret is a development value. Change both before anyone else can reach the process.
- **SQLite via `create_all`.** There is no migration tool. Schema changes on an existing `scheduler.db` are not upgraded automatically.
- **Most courses start unassigned.** Only the three spreadsheet teachers are seeded. Sessions without a teacher are stored as `TBA` and are not protected from overlapping each other. Assign real instructors before treating a generated timetable as final.
- **Solver budget is short.** The CP-SAT search defaults to 5 seconds and 4 workers. A returned schedule may be `FEASIBLE` rather than `OPTIMAL`.
- **English UI only.** `AppLocale` includes `am`, and Noto Sans Ethiopic is installed, but `useStrings()` always returns the English catalog.
- **Search and the bell are local UI.** The top bar filters rooms, courses, and teachers already loaded in the browser. It is not a server search, and there is no notification backend.
- **`PlaceholderPage` is unused.** Every sidebar destination (dashboard, rooms, courses, teachers, sections, generate, schedules, settings) is a real page.
- **Frontend checks are narrow.** Login attempt logic has a Node test (`frontend/tests/LoginPage.test.mjs`). There is no `npm test` script and no browser end-to-end suite. Backend coverage is the pytest suite under `backend/tests`.
- **Repository hygiene.** `.gitignore` keeps Python caches, virtualenvs, `node_modules`, frontend `dist`, local SQLite databases, and a `schedule/` directory out of Git. The old packaged app that used to live there has been deleted. It still exists in the initial commit until that history is rewritten.
- **No CI** is configured in this repository.

## Repository layout

```
schedule-management-system-
├── README.md                 this file
├── start.bat / start.ps1     launch the API and the built UI
├── .env.example              optional host, port, password, secret
├── backend/                  FastAPI app, solver, seed data, tests
└── frontend/                 React + Vite source and production build
```

## How a timetable is built

1. **Curriculum.** Courses belong to a year and a semester. The Excel `Label` column becomes `required_room_type` (`general`, `drawing`, `workshop`, `computer`, a custom type, or `none`). `Elective` ties a course to an upper-year stream. A course marked `none` is stored and is left out of generation.
2. **Sections.** Years 1–3 are numbered cohorts. Years 4–5 are streams: `thermal`, `motor`, `design`, `manufacturing`, `industrial`, `railway`. A course is offered only to sections in the same year whose stream matches the elective (or to every section in that year when the course is not an elective).
3. **Weekly meetings.** ECTS maps to one or more blocks. Defaults:

   | ECTS | Weekly hours | Blocks |
   | ---: | ---: | --- |
   | 2 | 1.5 | one short block |
   | 3 | 2.33 | one long block |
   | 5 | 3.83 | long + short |
   | 6 | 4.67 | two long blocks |
   | 7 | 6.17 | two long + one short |

   Short blocks use the 90-minute slots (`M2` 10:30–12:00, `A2` 16:00–17:30). Long blocks use the 140-minute slots (`M1` 08:00–10:20, `A1` 13:30–15:50). A 4-hour whole-morning or whole-afternoon block (`M_FULL`, `A_FULL`) is used only when that course has **4h opt-in**, or when generation is run with the global extended-block flag.
4. **Combining.** With auto-combine on, sections of the same course are merged into one room when some active room of the required type can hold the combined headcount. Otherwise each section stays separate.
5. **Solve.** Google OR-Tools CP-SAT places every meeting on a day, slot, and room.
6. **Publish.** The public portal reads the single published schedule.

### Hard constraints

- A room is never double-booked, including when a long slot overlaps a short slot.
- A section is never double-booked, including when several sections share a combined class.
- A named teacher is never double-booked, including across combined classes.
- The room type matches the course, and `student_count` is less than or equal to room capacity.
- The teacher is only placed in days and slot codes listed on their availability, and their total minutes that day stay within **Max hours/day** (default 6).
- When a course has several weekly blocks and that count fits in the working week, those blocks fall on different days.
- Locked sessions from a chosen earlier schedule stay pinned (same day, slot, and room) while the rest of the week is regenerated.

### Soft preferences

The objective prefers a tighter room (so a 15-student stream is less likely to take an 80-seat room), then earlier days, then earlier slots.

### When generation fails

The solver returns before search when a pre-check fails: no working days, no slots, no rooms, no course that can be scheduled, missing extended slots, a teacher with no compatible availability, an unknown room type, a section larger than every room of the required type, not enough weekly hours of a room type, a teacher over their weekly capacity, or a section with more meetings than weekly slots. If the model itself is infeasible, a second relaxed solve names up to six meetings that could not be placed and suggests a fix (add a room, relax availability, or stop combining sections).

Editing sections, rooms, or curriculum marks existing saved schedules **stale** and keeps their session snapshots. Historical rows store course, room, teacher, and section text so a later rename does not rewrite a saved timetable.

## Admin workspace

| Page | What you can do |
| --- | --- |
| Dashboard | Counts, published schedule, stale schedules, room-use and teacher-load summaries, shortcuts into generate and import |
| Rooms | Preset and custom rooms, capacity, active flag, custom room types, reset to the 11 preset rooms |
| Courses | Edit a row, toggle 4h opt-in, import `.xlsx` with preview (errors vs warnings), merge or replace, export the current curriculum |
| Teachers | Create instructors, set available days and slots, cap daily hours, assign courses and sections |
| Sections | Student counts, streams, combine groups; saving edits marks schedules stale |
| Generate | Academic year, semester, name, auto-combine, optional lock-from schedule, then generate. Failures list the constraint and a suggested fix |
| Schedules | Browse by year and section, teacher, room, or course. Move a session with live clash checks, lock or unlock a slot, lock and regenerate the rest, publish, print A4, download PDF |
| Settings | Working days (default Monday–Friday), lunch `12:00–13:30`, time slots (normal slots must be 1.5–3 hours; 4-hour blocks are the explicit exception), ECTS mapping, change password |
| Public portal | Read-only published timetable at `#view` or `/view`. Light and dark theme. Admin login from the same screen |

Excel columns, in order: `Year`, `Semester`, `Elective`, `code`, `Title`, `ECTS`, `Label`, `Teacher`. The importer trims non-breaking spaces, flags ECTS stored as text, and warns on duplicate codes that span semesters (the seed file warns on `MEng2072`).

### Preset rooms

| Room | Type | Capacity |
| --- | --- | --- |
| 310, 311, 313, 319 | general | 50 |
| 338, 339, nb011 | general | 80 |
| 320, 321 | drawing | 45 |
| Workshop | workshop | 45 |
| Lab-6 | computer | 45 |

Default day shape: `M1` 08:00–10:20, `M2` 10:30–12:00, lunch 12:00–13:30, `A1` 13:30–15:50, `A2` 16:00–17:30, plus optional `M_FULL` 08:00–12:00 and `A_FULL` 13:30–17:30.

## Architecture

```
Browser (React 18, TypeScript, Vite, Tailwind)
        │  cookie session, /api/*
        ▼
FastAPI  (uvicorn)  ── serves frontend/dist for non-API routes
        │
        ├── routers: auth, dashboard, public, rooms, courses,
        │            teachers, sections, settings, schedules
        ├── services: excel, seed, optimizer (CP-SAT), pdf (ReportLab),
        │             schedule_state (stale flags)
        └── SQLite  backend/data/scheduler.db
```

| Layer | Choice |
| --- | --- |
| API | FastAPI, Pydantic v2, Uvicorn |
| ORM | SQLAlchemy 2.x (`>=2.0.35,<2.1`) |
| Database | SQLite file `backend/data/scheduler.db` |
| Solver | Google OR-Tools CP-SAT (`ortools`) |
| Spreadsheets | openpyxl |
| PDF | ReportLab, A4 landscape, one sheet per section, teacher, or room |
| UI | React 18, TypeScript, Vite 6, Tailwind 3, Lucide icons |
| Auth | Salted scrypt password, HMAC-SHA256 session cookie `cs_v2_session` |

Vite dev server proxies `/api` to `http://127.0.0.1:8000`. Production mode does not need a second process: `app/main.py` mounts `frontend/dist` when `index.html` is present.

### HTTP API

All mutating admin routes require the session cookie. Interactive docs are at `http://127.0.0.1:8000/docs` while the server is running.

| Method | Path | Role |
| --- | --- | --- |
| GET | `/api/health` | Liveness and version |
| GET | `/api/auth/me` | Session status |
| POST | `/api/auth/login` | Password login |
| POST | `/api/auth/logout` | Clear session |
| POST | `/api/auth/change-password` | Rotate the admin password |
| GET | `/api/dashboard` | Admin summary counts |
| GET | `/api/public/schedule` | Published timetable, or `found: false` |
| GET/POST/PATCH/DELETE | `/api/rooms` | Rooms; also `/types`, `/reset` |
| GET | `/api/rooms/export?format=xlsx\|csv` | Download rooms |
| POST | `/api/rooms/import/preview`, `/api/rooms/import` | Preview validation, then merge valid rows |
| GET/POST/PATCH/DELETE | `/api/courses` | Curriculum |
| POST | `/api/courses/import/preview` | Validate an upload |
| POST | `/api/courses/import/commit` | Merge or replace |
| GET | `/api/courses/export` | Download `.xlsx` |
| GET/POST/PATCH/DELETE | `/api/teachers` | Instructors; `PUT /{id}/assignments` |
| GET | `/api/teachers/export?format=xlsx\|csv` | Download teachers |
| POST | `/api/teachers/import/preview`, `/api/teachers/import` | Preview validation, then merge valid rows |
| GET/POST/PATCH/DELETE | `/api/sections` | Cohorts; `PUT /combine-groups` |
| GET | `/api/sections/export?format=xlsx\|csv` | Download sections |
| POST | `/api/sections/import/preview`, `/api/sections/import` | Preview validation, then merge valid rows |
| GET/POST/DELETE | `/api/announcements` | Admin announcement create, list, and delete |
| GET | `/api/announcements/mine?year=&section_id=` | Audience-filtered banners for the current caller |
| GET | `/api/audit?entity_type=` | Admin audit log, newest first |
| GET/PUT | `/api/me/availability` | Signed-in teacher reads or replaces only their own availability |
| GET | `/api/me/sessions/{session_id}/suggestions` | Conflict-free room/slot suggestions for that teacher's session |
| GET | `/api/schedules/{id}/snapshots` | List saved copies for one schedule |
| POST | `/api/schedules/{id}/snapshots/{snapshot_id}/restore` | Restore a snapshot, with `confirm: true` for published schedules |
| GET/PUT | `/api/settings` | General settings and ECTS; slot create, patch, delete, reset |
| GET | `/api/schedules` | Saved timetables |
| POST | `/api/schedules/generate` | Run CP-SAT and save |
| GET/DELETE | `/api/schedules/{id}` | Detail or delete |
| POST | `/api/schedules/{id}/publish` | Publish, unpublish the previous one |
| PATCH | `/api/schedules/{id}/sessions/{session_id}` | Move, lock, or unlock with clash checks |
| GET | `/api/schedules/{id}/export?format=xlsx\|csv` | Download that schedule's sessions |
| POST | `/api/schedules/{id}/import/preview`, `/api/schedules/{id}/import` | Preview validation, then merge sessions into that schedule only |
| GET | `/api/schedules/{id}/pdf?view=section\|teacher\|room&section_id=...&teacher_id=...&room_id=...` | Full or single-entity A4 PDF |

## Run it (Windows)

Python 3.14 and Node.js are required for a from-source setup. Node is only required again when you change the UI; the committed `frontend/dist` is enough to serve the current interface.

### First-time install

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

cd ..\frontend
npm install
npm run build
```

`npm run build` runs `tsc -b` and Vite. Skip it when `frontend/dist/index.html` is already present and you have not changed the UI.

### Start

From the project folder:

```powershell
.\start.bat
```

Or:

```powershell
.\start.ps1
# custom port
backend\.venv\Scripts\python.exe backend\run.py --port 8080
```

Open **http://127.0.0.1:8000**.

- Students and staff use **view the public schedule** (or open `#view`). They see a timetable only after an admin publishes one.
- Admins sign in with the default password `admin123`, then change it from the sidebar or Settings.

Optional environment variables (see `.env.example`):

| Variable | Default |
| --- | --- |
| `SCHEDULER_HOST` | `127.0.0.1` |
| `SCHEDULER_PORT` | `8000` |
| `SCHEDULER_ADMIN_PASSWORD` | `admin123` (used only when the admin row is first created) |
| `SCHEDULER_SECRET_KEY` | development secret (signs session cookies) |
| `SCHEDULER_DB_URL` | `sqlite:///…/backend/data/scheduler.db` |

The admin password in the environment is applied when the account is first inserted. After that, change it in the app. The password hash lives in SQLite.

### UI development

Run the API and Vite together. Vite is on port 5173 and forwards `/api` to port 8000.

```powershell
# terminal 1
cd backend
.\.venv\Scripts\python.exe run.py --reload

# terminal 2
cd frontend
npm run dev
```

Open **http://127.0.0.1:5173**.

### Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

| File | What it checks |
| --- | --- |
| `tests/test_phase1.py` | Excel cleanup, 79 courses, 11 rooms, 6 slots, 18 sections, 3 teachers, idempotent re-seed, health, login, dashboard auth, password change |
| `tests/test_full_system.py` | Semester 2 generation is clash-free, combined vs split Year 1 courses, public portal, PDF bytes for section/teacher/room views, teacher double-booking and 4-hour slot conflicts, capacity and drawing-room diagnostics, slot duration rules, section edits preserving snapshots, Excel preview/merge/export, CSV/XLSX imports and exports, schedule-scoped session merge, Semester 1 generation and the legacy schedule PDF |

Login UI logic, separate from pytest:

```powershell
cd frontend
node --test tests/LoginPage.test.mjs
```

## Typical admin sequence

1. Sign in and change the default password.
2. Confirm rooms, or reset them to the preset catalog.
3. Import or edit the curriculum. Assign a teacher to each course and section you intend to schedule. Set 4h opt-in only on drawing or workshop labs that truly occupy a whole morning or afternoon.
4. Set section headcounts and upper-year streams.
5. Adjust days, lunch, slots, and ECTS rules if the department’s week differs from the preset.
6. On Generate, run the solver. Read the diagnostic list if it returns no timetable.
7. On Schedules, move or lock individual meetings, publish, then print or download the PDF.
8. Share `http://<host>:8000/#view` for the read-only portal.

## Data files

| Path | Purpose |
| --- | --- |
| `backend/data/subjects.xlsx` | Seed curriculum (79 courses) |
| `backend/data/2019-2.json` | Legacy reference timetable, imported as a draft |
| `backend/data/scheduler.db` | Live SQLite database created on first run (a copy may already be in the tree) |

Deleting `scheduler.db` and restarting recreates the schema and runs the seed again. That also restores the default admin password.

## Suggested next work

These are the gaps that matter if the tool leaves a single workstation:

1. Introduce schema migrations before the next model change.
2. Require a non-default `SCHEDULER_SECRET_KEY` and a changed admin password when `HOST` is not loopback.
3. Assign the remaining teachers (or block generation while required courses are still `TBA`).
4. Finish the Amharic catalog behind the existing `am` locale, or remove the unused locale until translations exist.
5. Add a frontend test script and a smoke path for generate → publish → public portal.
6. Raise or expose the solver time limit in the Generate form when the full year-and-stream model stops returning `OPTIMAL` inside 5 seconds.
