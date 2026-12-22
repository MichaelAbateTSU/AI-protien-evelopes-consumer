import { NextResponse, type NextRequest } from "next/server";
import { API_URL } from "@/lib/server";

/** Serves the API from the site's own origin, so no CORS or third-party cookies are needed. */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  return NextResponse.rewrite(new URL(pathname + search, API_URL));
}

export const config = { matcher: "/api/v1/:path*" };
