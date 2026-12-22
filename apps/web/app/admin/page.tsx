import type { Metadata } from "next";
import { cookies } from "next/headers";
import { AdminApp } from "@/components/admin/admin-app";
import { AdminLogin } from "@/components/admin/login";
import { ADMIN_COOKIE } from "@/lib/server";

export const metadata: Metadata = { title: "Admin", robots: { index: false } };

export default async function Page() {
  const signedIn = (await cookies()).has(ADMIN_COOKIE);
  return signedIn ? <AdminApp /> : <AdminLogin />;
}
