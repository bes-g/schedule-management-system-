export default function PublicTimetablePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col justify-center gap-4 px-6 py-16">
      <p className="text-sm font-medium text-muted-foreground">Mechanical Engineering</p>
      <h1 className="text-3xl font-semibold tracking-tight">Published timetable</h1>
      <p className="text-sm leading-6 text-muted-foreground">
        No timetable has been published yet. Check back after the department publishes this
        semester&apos;s schedule.
      </p>
      <a className="text-sm font-medium underline" href="/login">
        Admin login
      </a>
    </main>
  );
}
