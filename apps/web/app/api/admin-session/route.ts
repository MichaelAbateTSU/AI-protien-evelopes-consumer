import { NextResponse, type NextRequest } from "next/server";
import { ADMIN_COOKIE, API_URL } from "@/lib/server";

export async function POST(request: NextRequest) {
  const { key } = await request.json().catch(() => ({ key: null }));
  // Header values must be printable ASCII; anything else cannot be a valid key.
  if (typeof key !== "string" || !/^[\x21-\x7e]{1,200}$/.test(key)) {
    return NextResponse.json({ detail: "Enter the operator key" }, { status: 422 });
  }
  const check = await fetch(`${API_URL}/api/v1/admin/overview`, {
    headers: { "X-Admin-Key": key },
    cache: "no-store",
  }).catch(() => null);
  if (!check) return NextResponse.json({ detail: "The API is unavailable" }, { status: 502 });
  if (!check.ok) return NextResponse.json({ detail: "That key is not right" }, { status: 401 });

  const response = new NextResponse(null, { status: 204 });
  response.cookies.set(ADMIN_COOKIE, key, {
    httpOnly: true,
    sameSite: "strict",
    secure: process.env.NODE_ENV === "production" && process.env.ALLOW_INSECURE_COOKIES !== "true",
    path: "/",
    maxAge: 60 * 60 * 8,
  });
  return response;
}

export async function DELETE() {
  const response = new NextResponse(null, { status: 204 });
  response.cookies.delete(ADMIN_COOKIE);
  return response;
}
