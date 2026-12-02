import { loadEnvConfig } from "@next/env";
import { neonConfig, Pool } from "@neondatabase/serverless";
import bcrypt from "bcryptjs";
import { eq } from "drizzle-orm";
import { drizzle } from "drizzle-orm/neon-serverless";
import ws from "ws";
import { enrollments, instructors, sections, semesters, users } from "@/db/schema";

loadEnvConfig(process.cwd());
neonConfig.webSocketConstructor = ws;

const DEMO_ADMIN_EMAIL = process.env.SEED_ADMIN_EMAIL ?? "admin@mech.local";

const TEACHERS = [
  { email: "teacher.a@mech.local", name: "Demo Teacher A" },
  { email: "teacher.b@mech.local", name: "Demo Teacher B" },
] as const;

const STUDENTS = [
  { email: "student.a@mech.local", name: "Demo Student A", section: "1" },
  { email: "student.b@mech.local", name: "Demo Student B", section: "1" },
  { email: "student.c@mech.local", name: "Demo Student C", section: "2" },
] as const;

function requiredEnv(name: string): string {
  const value = process.env[name]?.trim();
  if (!value) {
    throw new Error(`Set ${name} before running the seed script.`);
  }
  return value;
}

async function main() {
  const url = requiredEnv("DATABASE_URL");
  const adminPassword = requiredEnv("SEED_ADMIN_PASSWORD");
  const teacherPassword = requiredEnv("SEED_TEACHER_PASSWORD");
  const studentPassword = requiredEnv("SEED_STUDENT_PASSWORD");

  const pool = new Pool({ connectionString: url });
  const db = drizzle(pool);

  const adminHash = await bcrypt.hash(adminPassword, 12);
  const teacherHash = await bcrypt.hash(teacherPassword, 12);
  const studentHash = await bcrypt.hash(studentPassword, 12);

  const [semester] = await db
    .insert(semesters)
    .values({
      name: "2026/27 Semester 2",
      academicYear: 2026,
      term: 2,
      startsOn: "2026-02-09",
      endsOn: "2026-06-12",
    })
    .onConflictDoUpdate({
      target: [semesters.academicYear, semesters.term],
      set: {
        name: "2026/27 Semester 2",
        startsOn: "2026-02-09",
        endsOn: "2026-06-12",
      },
    })
    .returning();

  if (!semester) {
    throw new Error("Semester seed did not return a row.");
  }

  const [admin] = await db
    .insert(users)
    .values({
      name: "Demo Admin",
      email: DEMO_ADMIN_EMAIL.toLowerCase(),
      passwordHash: adminHash,
      role: "admin",
    })
    .onConflictDoUpdate({
      target: users.email,
      set: { name: "Demo Admin", passwordHash: adminHash, role: "admin" },
    })
    .returning();

  if (!admin) throw new Error("Admin seed did not return a row.");

  const teacherRows = [];
  for (const teacher of TEACHERS) {
    const [row] = await db
      .insert(users)
      .values({
        name: teacher.name,
        email: teacher.email,
        passwordHash: teacherHash,
        role: "teacher",
      })
      .onConflictDoUpdate({
        target: users.email,
        set: { name: teacher.name, passwordHash: teacherHash, role: "teacher" },
      })
      .returning();
    if (!row) throw new Error(`Teacher seed failed for ${teacher.email}.`);
    teacherRows.push(row);
    await db
      .insert(instructors)
      .values({
        userId: row.id,
        department: "Mechanical Engineering",
        availabilityPrefs: { preferred: [], blocked: [] },
      })
      .onConflictDoUpdate({
        target: instructors.userId,
        set: { department: "Mechanical Engineering" },
      });
  }

  const sectionByName = new Map<string, string>();
  for (const section of [
    { name: "1", year: 1, studentCount: 38 },
    { name: "1", year: 2, studentCount: 32 },
  ]) {
    const existing = await db
      .select()
      .from(sections)
      .where(eq(sections.semesterId, semester.id));
    const found = existing.find((row) => row.year === section.year && row.name === section.name);
    if (found) {
      sectionByName.set(`${section.year}:${section.name}`, found.id);
      continue;
    }
    const [created] = await db
      .insert(sections)
      .values({ ...section, semesterId: semester.id })
      .returning();
    if (!created) throw new Error(`Section seed failed for year ${section.year}.`);
    sectionByName.set(`${section.year}:${section.name}`, created.id);
  }

  const year1 = sectionByName.get("1:1");
  const year2 = sectionByName.get("2:1");
  if (!year1 || !year2) throw new Error("Section ids were not created.");

  for (const student of STUDENTS) {
    const [row] = await db
      .insert(users)
      .values({
        name: student.name,
        email: student.email,
        passwordHash: studentHash,
        role: "student",
      })
      .onConflictDoUpdate({
        target: users.email,
        set: { name: student.name, passwordHash: studentHash, role: "student" },
      })
      .returning();
    if (!row) throw new Error(`Student seed failed for ${student.email}.`);
    const sectionId = student.section === "2" ? year2 : year1;
    await db
      .insert(enrollments)
      .values({ userId: row.id, sectionId, semesterId: semester.id })
      .onConflictDoNothing();
  }

  await pool.end();
  console.log("Seeded demo admin, teachers, students, semester, and sections.");
  console.log(`Admin email: ${DEMO_ADMIN_EMAIL.toLowerCase()}`);
  console.log(`Teacher emails: ${teacherRows.map((row) => row.email).join(", ")}`);
}

main().catch((error: unknown) => {
  const message = error instanceof Error ? error.message : "Seed failed.";
  console.error(message);
  process.exit(1);
});
