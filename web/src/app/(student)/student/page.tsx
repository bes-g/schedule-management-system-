import { RoleHome } from "@/features/auth/role-home";
import { requireRole } from "@/lib/rbac";

export default async function StudentPage() {
  const session = await requireRole("student");
  return (
    <RoleHome
      title="Student"
      name={session.user.name ?? "Student"}
      email={session.user.email ?? ""}
      role="student"
    />
  );
}
