import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Order received", robots: { index: false } };

export default function Page() {
  return (
    <div className="page">
      <h1>Thank you for your order</h1>
      <p className="mt-3 max-w-xl text-lg">
        We will email you as soon as your payment is confirmed. If you chose a recurring delivery, you will
        also get a link to manage it.
      </p>
      <Link href="/results" className="button mt-6">Back to my routine</Link>
    </div>
  );
}
