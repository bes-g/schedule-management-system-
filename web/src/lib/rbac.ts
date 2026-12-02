import { redirect } from "next/navigation";
import { auth } from "@/lib/auth";
import { homePathForRole, isRole, type UserRole } from "@/lib/roles";

export async function requireRole(...allowed: UserRole[]) {
  const session = await auth();
  const role = session?.user?.role;
  if (!session?.user || !isRole(role)) {
    redirect("/login");
  }
  if (!allowed.includes(role)) {
    redirect(homePathForRole(role));
  }
  return session;
}
