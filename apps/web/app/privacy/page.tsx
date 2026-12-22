import type { Metadata } from "next";
import Link from "next/link";
import { POLICY_UPDATED } from "@/lib/site";

export const metadata: Metadata = { title: "Privacy" };

export default function Page() {
  return (
    <div className="page">
      <article className="prose-page">
        <h1>Privacy notice</h1>
        <p className="notice">Draft, {POLICY_UPDATED}. A lawyer must review this before launch.</p>
        <h2>What we collect</h2>
        <ul>
          <li>Your assessment answers: age range, how your skin feels, preferences, ingredients to avoid and budget.</li>
          <li>Your email address, only if you give it to us.</li>
          <li>Order and delivery details if you buy from us. Stripe handles your card. We never see the number.</li>
          <li>Anonymous counts of how many people start and finish the assessment.</li>
          <li>Anything you write in a reaction report.</li>
        </ul>
        <p>We do not ask for photos or medical history. The service is for adults only.</p>
        <h2>How we use it</h2>
        <p>
          We use your answers to create your routine and, in groups of five or more, to learn what people
          want. We do not sell your answers or share them with advertisers. There are no advertising trackers
          on this site.
        </p>
        <p>
          If AI writes your summary, we send the AI provider your goal, texture, fragrance and budget
          preferences and the chosen products. We do not send your name, email or age.
        </p>
        <p>
          When you follow a seller link, we record the click and send the seller a random reference so a sale
          can be credited to us. The seller does not receive your answers.
        </p>
        <h2>How long we keep it</h2>
        <p>
          Routines not saved to an account are deleted after one year. Order records and reaction reports are
          kept as long as the law requires.
        </p>
        <h2>Your choices</h2>
        <ul>
          <li>Download or delete a routine from <Link href="/results" className="link">My routine</Link>.</li>
          <li>Download or delete everything in your <Link href="/account" className="link">account</Link>.</li>
          <li>Marketing emails are optional, and every one has an unsubscribe link.</li>
        </ul>
        <p>
          Your routine is stored in this browser so you can return to it. Clearing your browser data removes
          your access, so download it first if you want to keep it.
        </p>
      </article>
    </div>
  );
}
