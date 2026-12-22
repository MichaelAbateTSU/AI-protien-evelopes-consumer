import { NextResponse, type NextRequest } from "next/server";
import { ADMIN_COOKIE, API_URL } from "@/lib/server";

type Context = { params: Promise<{ path: string[] }> };

/** Adds the operator key from an HTTP-only cookie, so page scripts never see it. */
async function forward(request: NextRequest, { params }: Context) {
  const key = request.cookies.get(ADMIN_COOKIE)?.value;
  if (!key) return NextResponse.json({ detail: "Sign in again" }, { status: 401 });

  const path = (await params).path.map(encodeURIComponent).join("/");
  const headers = new Headers({ "X-Admin-Key": key });
  const type = request.headers.get("content-type");
  if (type) headers.set("Content-Type", type);

  const upstream = await fetch(`${API_URL}/api/v1/admin/${path}${request.nextUrl.search}`, {
    method: request.method,
    headers,
    body: request.method === "GET" ? undefined : await request.arrayBuffer(),
    cache: "no-store",
  }).catch(() => null);
  if (!upstream) return NextResponse.json({ detail: "The API is unavailable" }, { status: 502 });

  return new NextResponse(upstream.status === 204 ? null : upstream.body, {
    status: upstream.status,
    headers: { "Content-Type": upstream.headers.get("content-type") ?? "application/json", "Cache-Control": "no-store" },
  });
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH };
