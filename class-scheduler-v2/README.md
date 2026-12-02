# University Class Scheduling & Resource Optimization System (`class-scheduler-v2`)

Clash-free timetable optimization and A4-printable scheduling for an engineering department. Version **2.0.0**.

The full repository write-up — current stage, architecture, API, seed data, solver rules, and known gaps — is in the [root README](../README.md). This file is the quick start for this folder.

**Current stage:** the admin workspace, CP-SAT generator, Excel import, public portal, print, and PDF export run locally for a single admin on SQLite. The public portal is empty until a schedule is published (the imported 2019/2020 reference stays a draft). Only three teachers are seeded; other sessions are `TBA` until you assign instructors. Change the default password `admin123` and `SCHEDULER_SECRET_KEY` before exposing the server beyond this machine.

## Stack & Architecture

- **Backend**: Python 3.14, FastAPI, SQLAlchemy (`>=2.0.35,<2.1.0`), SQLite, Google OR-Tools CP-SAT, `openpyxl`, ReportLab (pure-Python A4 landscape PDF export).
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS (Light/Dark theme, responsive sidebar, dedicated A4 landscape `@media print` stylesheet).
- **Seed Data**: Automatically seeds `backend/data/subjects.xlsx` (79 normalized courses), preset rooms (`310`, `311`, `313`, `319`, `338`, `339`, `nb011`, `320`, `321`, `Workshop`, `Lab-6`), preset teachers, default time slots & ECTS mapping, default Year 1–5 cohorts/streams, and the imported legacy reference schedule (`2019-2.json`).

---

## Setup & Run (Windows, No Admin Rights, No `.exe`)

### 1. First-Time Install (only needed if setting up on a fresh machine)

```powershell
cd class-scheduler-v2\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

cd ..\frontend
npm install
npm run build
```

### 2. Start the Application

From `class-scheduler-v2`:

```powershell
.\start.bat
```

Or specify a custom port (default `8000`):

```powershell
backend\.venv\Scripts\python.exe backend\run.py --port 8080
```

Open **http://127.0.0.1:8000** in your browser.

- **Students & Staff** see the read-only published schedule portal immediately (no login needed).
- **Admins** click **Admin Login** (default password: `admin123`) to access the full scheduling workspace.

### 3. Run Automated Tests

```powershell
cd class-scheduler-v2\backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Short Admin User Guide

1. **Change Default Password**: Click **Change Password** in the sidebar footer (or inside **Settings**) right after your first login.
2. **Rooms**: Review preset classrooms, capacities, and specialized room types (`general`, `drawing`, `workshop`, `computer`). You can add custom room types, deactivate rooms temporarily, or click **Reset to Preset Rooms**.
3. **Courses & Excel Import**:
   - Upload a curriculum `.xlsx` file with columns `Year, Semester, Elective, code, Title, ECTS, Label, Teacher`.
   - The preview flags errors (duplicates, missing required values) and warnings (non-breaking spaces, ECTS stored as text, cross-semester codes) before you choose **Merge** or **Replace All**.
   - Click **Download Excel (.xlsx)** anytime to export the current curriculum, or click Edit on any single row (including toggling the **4h Opt-In** exception for drawing/workshop labs).
4. **Teachers**: Add instructors, assign courses & sections, set available days/time slots, and cap **Max Hours/Day**. Teachers are strictly protected against double-booking, even across combined classes.
5. **Sections**: Add or delete sections per year, edit student counts, or adjust upper-year streams (`thermal`, `motor`, `design`, `manufacturing`, `industrial`, `railway`). Saving section edits marks existing schedules as needing regeneration without corrupting saved snapshots.
6. **Time Slots & ECTS Rules (Settings)**: Configure active class days (default Monday–Friday), lunch break (`12:00–13:30`), class slot windows (normal slots validated between `1.5h` and `3h`; `4h` whole-morning/whole-afternoon blocks allowed only as an explicit exception), and ECTS-to-weekly-hours mapping.
7. **Generate & Schedules**:
   - Follow the 5-step setup bar on **Generate** and click **Generate Schedule**.
   - If no valid schedule exists, review the exact failing constraint diagnostics (e.g., insufficient drawing-room hours or oversized section capacity) and suggested fix.
   - Open any saved schedule in **Schedules** to browse **By Year & Section**, **By Teacher**, **By Room**, or **By Course**, lock individual slots (`Lock & Regenerate Rest`), move sessions with live clash detection, publish to the public portal, **Print A4** (one table per page in landscape), or **Download PDF**.
