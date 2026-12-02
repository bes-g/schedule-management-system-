import { redirect } from "next/navigation";
import { auth } from "@/lib/auth";
import { homePathForRole, isRole } from "@/lib/roles";

export default async function HomePage() {
  const session = await auth();
  const role = session?.user?.role;
  if (!session?.user || !isRole(role)) {
    redirect("/login");
  }
  redirect(homePathForRole(role));
}
