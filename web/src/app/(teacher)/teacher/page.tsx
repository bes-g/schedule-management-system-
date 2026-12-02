import { RoleHome } from "@/features/auth/role-home";
import { requireRole } from "@/lib/rbac";

export default async function TeacherPage() {
  const session = await requireRole("teacher");
  return (
    <RoleHome
      title="Teacher"
      name={session.user.name ?? "Teacher"}
      email={session.user.email ?? ""}
      role="teacher"
    />
  );
}
