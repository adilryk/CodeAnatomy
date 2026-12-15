// Auth.js (GitHub sign-in, identity only — repository access uses the read-only GitHub App).
// Sign-in is optional: without GITHUB_CLIENT_ID/SECRET + AUTH_SECRET the app runs anonymously.
import NextAuth, { type Session } from "next-auth";
import GitHub from "next-auth/providers/github";

export const authEnabled = Boolean(
  process.env.GITHUB_CLIENT_ID && process.env.GITHUB_CLIENT_SECRET && process.env.AUTH_SECRET,
);

const nextAuth = NextAuth({
  providers: authEnabled
    ? [GitHub({ clientId: process.env.GITHUB_CLIENT_ID, clientSecret: process.env.GITHUB_CLIENT_SECRET })]
    : [],
  session: { strategy: "jwt", maxAge: 7 * 24 * 3600 },
  trustHost: true,
  secret: process.env.AUTH_SECRET || "codeviva-auth-disabled",
  callbacks: {
    jwt({ token, profile }) {
      if (profile) {
        token.githubId = String(profile.id);
        token.login = typeof profile.login === "string" ? profile.login : undefined;
      }
      return token;
    },
    session({ session, token }) {
      return {
        ...session,
        user: { ...session.user, githubId: token.githubId as string | undefined, login: token.login as string | undefined },
      };
    },
  },
});

export const { handlers, signIn, signOut } = nextAuth;

export type AppSession = Session & { user?: Session["user"] & { githubId?: string; login?: string } };

export async function getSession(): Promise<AppSession | null> {
  if (!authEnabled) return null;
  return (await nextAuth.auth()) as AppSession | null;
}
