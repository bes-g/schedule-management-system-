# ClassScheduler (Next.js)

Mechanical Engineering department scheduler. This folder is the Next.js 15 app. The previous FastAPI app in `class-scheduler-v2` is still in the repository and is not used by this app.

Phase 1 includes the preserved login screen, Auth.js credentials sessions, role homes for admin, teacher, and student, and the Drizzle schema on Neon. Later phases add timetable editing.

## Stack

- Next.js 15 App Router, TypeScript, Tailwind CSS, shadcn/ui
- PostgreSQL on Neon, Drizzle ORM, `@neondatabase/serverless`
- Auth.js credentials provider, JWT sessions, roles `admin`, `teacher`, `student`
- Zod validation, TanStack Query, Vitest

## Neon

1. Create a free project at [https://neon.tech](https://neon.tech).
2. Copy the **pooled** connection string.
3. In this folder, copy `.env.example` to `.env.local` and set `DATABASE_URL`.
4. Set `AUTH_SECRET` to a long random string (`npx auth secret` or `openssl rand -base64 32`).
5. Set `AUTH_URL=http://localhost:3000`.
6. Set `SEED_ADMIN_PASSWORD`, `SEED_TEACHER_PASSWORD`, and `SEED_STUDENT_PASSWORD`.

Apply migrations and seed:

```powershell
npm run db:migrate
npm run db:seed
```

The seed creates:

| Role | Email | Password |
| --- | --- | --- |
| admin | `SEED_ADMIN_EMAIL` (default `admin@mech.local`) | `SEED_ADMIN_PASSWORD` |
| teacher | `teacher.a@mech.local`, `teacher.b@mech.local` | `SEED_TEACHER_PASSWORD` |
| student | `student.a@mech.local`, `student.b@mech.local`, `student.c@mech.local` | `SEED_STUDENT_PASSWORD` |

It also creates the 2026/27 Semester 2 row and two sections. Room and instructor double-booking is rejected in Postgres with `btree_gist` exclusion constraints on non-cancelled `schedule_entries`.

## Run locally

```powershell
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). Signed-out visitors land on the login page. After sign-in, admin, teacher, and student accounts go to `/admin`, `/teacher`, and `/student`. The public timetable link on the login card opens `/timetable`.

## Checks

```powershell
npm test
npx tsc --noEmit
npm run build
```

## Vercel

1. Import this repository and set the project root to `web`.
2. Add the same environment variables as `.env.example`. Set `AUTH_URL` to the production URL, for example `https://your-app.vercel.app`.
3. `RESEND_API_KEY` can stay empty until email notifications are added.
4. Run `npm run db:migrate` against the Neon database before the first deploy (from your machine, or a release step). The app does not write files at runtime and does not run migrations on boot.

Do not commit `.env.local` or real passwords.
