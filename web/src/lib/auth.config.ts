import type { NextAuthConfig } from "next-auth";
import { isRole } from "@/lib/roles";

export const authConfig = {
  trustHost: true,
  session: { strategy: "jwt" },
  pages: {
    signIn: "/login",
  },
  providers: [],
  callbacks: {
    jwt({ token, user }) {
      if (user?.id) {
        token.id = user.id;
      }
      if (user && "role" in user && isRole(user.role)) {
        token.role = user.role;
      }
      return token;
    },
    session({ session, token }) {
      if (typeof token.id === "string") {
        session.user.id = token.id;
      }
      if (isRole(token.role)) {
        session.user.role = token.role;
      }
      return session;
    },
  },
} satisfies NextAuthConfig;
