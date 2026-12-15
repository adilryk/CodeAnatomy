import { NextResponse, type NextRequest } from "next/server";

// Give every browser a random anonymous id (httpOnly) so usage/rate limits and
// conversations are per-visitor without requiring sign-in.
export function middleware(req: NextRequest) {
  const res = NextResponse.next();
  if (!req.cookies.get("cv_cid")) {
    res.cookies.set("cv_cid", crypto.randomUUID(), {
      httpOnly: true,
      sameSite: "lax",
      secure: req.nextUrl.protocol === "https:",
      path: "/",
      maxAge: 60 * 60 * 24 * 365,
    });
  }
  return res;
}

export const config = { matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"] };
