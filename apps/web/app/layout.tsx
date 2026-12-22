import type { Metadata } from "next";
import Link from "next/link";
import { SITE_NAME } from "@/lib/site";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: `${SITE_NAME}: a skincare routine in three products or fewer`, template: `%s | ${SITE_NAME}` },
  description:
    "Answer a few questions about your preferences and budget. Get three skincare products or fewer, with the reason for each pick.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-dvh flex-col">
        <a href="#main" className="button sr-only focus:not-sr-only focus:absolute focus:m-2">
          Skip to content
        </a>
        <header className="border-b border-line bg-card">
          <div className="mx-auto flex max-w-[68rem] flex-wrap items-center gap-x-6 gap-y-1 px-5 py-3">
            <Link href="/" className="mr-auto text-lg font-bold tracking-tight">
              {SITE_NAME}
            </Link>
            <nav aria-label="Main" className="flex gap-5 text-sm font-medium">
              <Link href="/how-it-works" className="py-2 hover:underline">How it works</Link>
              <Link href="/learn" className="py-2 hover:underline">Learn</Link>
              <Link href="/results" className="py-2 hover:underline">My routine</Link>
            </nav>
          </div>
        </header>
        <main id="main" className="flex-1">{children}</main>
        <footer className="border-t border-line bg-card text-sm text-muted">
          <div className="mx-auto max-w-[68rem] space-y-3 px-5 py-8">
            <p className="max-w-3xl">
              We may earn a commission when you buy through links on this site. It never affects which
              products we pick. We give cosmetic product information, not medical advice.
            </p>
            <nav aria-label="Footer" className="flex flex-wrap gap-x-5 gap-y-2">
              <Link href="/report-reaction" className="link">Report a reaction</Link>
              <Link href="/privacy" className="link">Privacy</Link>
              <Link href="/terms" className="link">Terms</Link>
              <Link href="/account" className="link">Account</Link>
            </nav>
          </div>
        </footer>
      </body>
    </html>
  );
}
