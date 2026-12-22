import Link from "next/link";
import { LandingTracker } from "@/components/landing-tracker";
import { EmailForm } from "@/components/email-form";

const SHELF = [
  { label: "Cleanser", height: "h-40", width: "w-16", cap: "w-8" },
  { label: "Serum or shave", height: "h-28", width: "w-14", cap: "w-5" },
  { label: "Moisturizer", height: "h-20", width: "w-24", cap: "w-24" },
];

export default function Home() {
  return (
    <>
      <LandingTracker />
      <section className="bg-bottle text-white">
        <div className="mx-auto grid max-w-[68rem] items-end gap-10 px-5 pt-14 md:grid-cols-[3fr_2fr] md:pt-20">
          <div className="pb-6 md:pb-20">
            <h1>Skincare you will finish, in three products or fewer</h1>
            <p className="mt-5 max-w-xl text-lg text-mist">
              Tell us what you like, what you avoid and what you want to spend. We match you to a short
              routine and show you why each product made it.
            </p>
            <Link
              href="/assessment"
              className="button mt-8 border-amber bg-amber text-ink hover:!bg-white"
            >
              Find my routine
            </Link>
            <p className="mt-3 text-sm text-mist">About a minute. No account, photos or medical questions.</p>
          </div>
          <div aria-hidden className="flex items-end justify-center gap-6 border-b-8 border-amber px-4">
            {SHELF.map((item) => (
              <div key={item.label} className="flex flex-col items-center">
                <div className={`${item.cap} h-4 rounded-t bg-amber`} />
                <div className={`${item.width} ${item.height} rounded-t-lg bg-mist p-2`}>
                  <div className="h-full rounded border border-bottle/40" />
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <div className="page space-y-16">
        <section className="grid gap-x-10 gap-y-8 md:grid-cols-3">
          <div>
            <h2>Your limits come first</h2>
            <p className="mt-2 text-muted">
              Over budget, contains something you avoid, or missing paperwork? It is out before we rank
              anything.
            </p>
          </div>
          <div>
            <h2>You can check our work</h2>
            <p className="mt-2 text-muted">
              Every pick comes with its score, its ingredients and how much evidence stands behind it.
              Read <Link href="/how-it-works" className="link">how ranking works</Link>.
            </p>
          </div>
          <div>
            <h2>Commission stays out</h2>
            <p className="mt-2 text-muted">
              Some links pay us. The ranking code never sees which ones, or how much.
            </p>
          </div>
        </section>

        <section className="card grid gap-6 md:grid-cols-2 md:p-8">
          <div>
            <h2>What about protein envelopes?</h2>
            <p className="mt-2 text-muted">
              Some cosmetics carry ingredients inside tiny capsules, and a few use protein for the shell.
              We are looking into whether that makes a difference you would notice. Until we have evidence,
              we will not charge you for it.
            </p>
            <Link href="/learn/what-is-encapsulation" className="link mt-3 inline-block">
              What encapsulation means
            </Link>
          </div>
          <div>
            <h3>Hear what we find</h3>
            <EmailForm endpoint="/api/v1/waitlist" button="Keep me posted" />
          </div>
        </section>
      </div>
    </>
  );
}
