import NextAuth from "next-auth";
import { NextResponse } from "next/server";
import { authConfig } from "@/lib/auth.config";
import { homePathForRole, isRole } from "@/lib/roles";

const { auth } = NextAuth(authConfig);

export default auth((req) => {
  const path = req.nextUrl.pathname;
  const role = req.auth?.user?.role;
  const loggedIn = Boolean(req.auth?.user && isRole(role));
  const home = isRole(role) ? homePathForRole(role) : "/login";

  if (path === "/login") {
    if (loggedIn) {
      return NextResponse.redirect(new URL(home, req.nextUrl));
    }
    return NextResponse.next();
  }

  const zone = path.startsWith("/admin")
    ? "admin"
    : path.startsWith("/teacher")
      ? "teacher"
      : path.startsWith("/student")
        ? "student"
        : null;

  if (!zone) return NextResponse.next();
  if (!loggedIn || !isRole(role)) {
    return NextResponse.redirect(new URL("/login", req.nextUrl));
  }
  if (role !== zone) {
    return NextResponse.redirect(new URL(home, req.nextUrl));
  }
  return NextResponse.next();
});

export const config = {
  matcher: ["/login", "/admin/:path*", "/teacher/:path*", "/student/:path*"],
};
