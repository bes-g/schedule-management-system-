export const USER_ROLES = ["admin", "teacher", "student"] as const;

export type UserRole = (typeof USER_ROLES)[number];

export function isRole(value: unknown): value is UserRole {
  return typeof value === "string" && USER_ROLES.some((role) => role === value);
}

export function homePathForRole(role: UserRole): "/admin" | "/teacher" | "/student" {
  if (role === "admin") return "/admin";
  if (role === "teacher") return "/teacher";
  return "/student";
}
