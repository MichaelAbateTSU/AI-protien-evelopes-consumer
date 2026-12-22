import type { Metadata } from "next";
import Link from "next/link";
import { POLICY_UPDATED } from "@/lib/site";

export const metadata: Metadata = { title: "Terms" };

export default function Page() {
  return (
    <div className="page">
      <article className="prose-page">
        <h1>Terms of use</h1>
        <p className="notice">Draft, {POLICY_UPDATED}. A lawyer must review this before launch.</p>
        <h2>What the service does</h2>
        <p>
          We compare cosmetic products with the preferences you give us. We do not diagnose or treat any
          condition, and results vary. Check the label before you use a product, especially if you have an
          allergy. Formulas can change.
        </p>
        <h2>Who can use it</h2>
        <p>You must be 18 or older and in the United States.</p>
        <h2>Links and prices</h2>
        <p>
          Some links are paid. If you buy from another seller, your contract is with them, and their price,
          delivery and returns terms apply.
        </p>
        <h2>Recurring deliveries</h2>
        <p>
          If you choose a recurring delivery, we charge your card at the interval you pick until you cancel.
          We email you a link to skip, change or cancel, and a reminder before each renewal.
        </p>
        <h2>Reactions</h2>
        <p>
          Stop using a product that irritates your skin and{" "}
          <Link href="/report-reaction" className="link">tell us about it</Link>. In an emergency, call 911.
        </p>
      </article>
    </div>
  );
}
