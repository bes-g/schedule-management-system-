import { RoleHome } from "@/features/auth/role-home";
import { requireRole } from "@/lib/rbac";

export default async function AdminPage() {
  const session = await requireRole("admin");
  return (
    <RoleHome
      title="Admin"
      name={session.user.name ?? "Admin"}
      email={session.user.email ?? ""}
      role="admin"
    />
  );
}
