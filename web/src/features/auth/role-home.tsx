import { SignOutForm } from "@/features/auth/sign-out-form";
import type { UserRole } from "@/lib/roles";

export function RoleHome({
  title,
  name,
  email,
  role,
}: {
  title: string;
  name: string;
  email: string;
  role: UserRole;
}) {
  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col justify-center gap-6 px-6 py-16">
      <div>
        <p className="text-sm font-medium text-muted-foreground">Mechanical Engineering</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">{title}</h1>
      </div>
      <dl className="grid gap-3 rounded-xl border bg-card p-5 text-sm">
        <div>
          <dt className="text-muted-foreground">Name</dt>
          <dd className="font-medium">{name}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Email</dt>
          <dd className="font-medium">{email}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Role</dt>
          <dd className="font-medium capitalize">{role}</dd>
        </div>
      </dl>
      <SignOutForm />
    </main>
  );
}
