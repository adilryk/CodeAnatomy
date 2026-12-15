// Same-origin proxy to the FastAPI backend. It attaches identity server-side:
// a short-lived HS256 token for signed-in users, or the anonymous client id cookie.
// Streams responses (SSE chat, downloads) straight through.
import { SignJWT } from "jose";
import { cookies, headers } from "next/headers";
import type { NextRequest } from "next/server";
import { getSession } from "@/auth";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const FORWARD_REQ = ["content-type", "accept", "x-llm-api-key", "x-llm-model"];
const FORWARD_RES = ["content-type", "content-disposition", "retry-after", "cache-control"];
const SAFE_PATH = /^[A-Za-z0-9._~\-/]+$/;

async function backendToken(): Promise<string | null> {
  const session = await getSession();
  const githubId = session?.user?.githubId;
  if (!githubId || !process.env.AUTH_SECRET) return null;
  return new SignJWT({ login: session.user?.login })
    .setProtectedHeader({ alg: "HS256" })
    .setSubject(githubId)
    .setIssuedAt()
    .setExpirationTime("10m")
    .sign(new TextEncoder().encode(process.env.AUTH_SECRET));
}

async function proxy(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const joined = path.join("/");
  if (!SAFE_PATH.test(joined) || joined.includes("..")) {
    return Response.json({ code: "invalid_request", detail: "Bad path", status: 400 }, { status: 400 });
  }
  const url = `${API_URL}/api/v1/${joined}${req.nextUrl.search}`;
  const h = new Headers();
  for (const k of FORWARD_REQ) {
    const v = req.headers.get(k);
    if (v) h.set(k, v);
  }
  const jar = await cookies();
  const cid = jar.get("cv_cid")?.value;
  if (cid) h.set("x-client-id", cid);
  const token = await backendToken();
  if (token) h.set("authorization", `Bearer ${token}`);
  const incoming = await headers();
  const ip = incoming.get("x-forwarded-for") ?? incoming.get("x-real-ip");
  if (ip) h.set("x-forwarded-for", ip);

  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method: req.method,
      headers: h,
      body: req.method === "GET" || req.method === "HEAD" ? undefined : await req.text(),
      cache: "no-store",
      signal: req.signal,
    });
  } catch {
    return Response.json(
      { code: "upstream_error", detail: "The CodeAnatomy API is unreachable. Is the backend running?", status: 502 },
      { status: 502 },
    );
  }
  const out = new Headers();
  for (const k of FORWARD_RES) {
    const v = upstream.headers.get(k);
    if (v) out.set(k, v);
  }
  if (out.get("content-type")?.startsWith("text/event-stream")) out.set("x-accel-buffering", "no");
  return new Response(upstream.body, { status: upstream.status, headers: out });
}

export { proxy as GET, proxy as POST, proxy as DELETE };
