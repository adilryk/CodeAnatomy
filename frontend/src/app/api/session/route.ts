import { NextResponse } from "next/server";
import { authEnabled, getSession } from "@/auth";

// Minimal session info for client components (no tokens).
export async function GET() {
  const session = await getSession();
  return NextResponse.json({ authEnabled, login: session?.user?.login ?? null, image: session?.user?.image ?? null });
}
