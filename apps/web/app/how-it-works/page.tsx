import type { Metadata } from "next";
import Link from "next/link";
import type { Options } from "@/lib/api";
import { API_URL } from "@/lib/server";

export const metadata: Metadata = { title: "How it works" };
export const dynamic = "force-dynamic";

const FACTORS: Record<string, string> = {
  preference: "Suits your goal and how your skin feels",
  budget: "Costs less of your budget",
  evidence: "Has stronger evidence behind it",
  texture: "Has the texture you like",
  simplicity: "Fits when you will use it",
  satisfaction: "Rated well by people who bought it",
};

export default async function Page() {
  const options = await fetch(`${API_URL}/api/v1/options`, { cache: "no-store" })
    .then((r) => (r.ok ? (r.json() as Promise<Options>) : null))
    .catch(() => null);
  return (
    <div className="page">
      <article className="prose-page">
        <h1>How we choose your routine</h1>
        <p>
          The picks come from fixed rules, not from a chatbot. The same answers and the same catalog always
          give the same routine.
        </p>
        <h2>First, we rule products out</h2>
        <p>
          We drop anything that costs more than your budget, contains an ingredient you avoid, is a type you
          already own, is unavailable, or has missing or outdated paperwork.
        </p>
        <h2>Then we score what is left</h2>
        {options && (
          <table className="mt-4 w-full text-left">
            <thead>
              <tr className="border-b border-line"><th className="py-2">A product scores higher if it</th><th className="py-2 text-right">Weight</th></tr>
            </thead>
            <tbody>
              {Object.entries(options.ranking_weights).map(([name, weight]) => (
                <tr key={name} className="border-b border-line">
                  <td className="py-2">{FACTORS[name] ?? name}</td>
                  <td className="py-2 text-right tabular-nums">{Math.round(weight * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p>
          We compare every combination that fits your budget. A product has to add enough to earn its place,
          so you may get fewer than you asked for.
        </p>
        <h2>How we make money</h2>
        <p>
          We may earn a commission when you buy through a link, and we may sell our own products. The scoring
          code has no access to commission rates or margins. Our own products follow the same rules.
        </p>
        <h2>Where AI comes in</h2>
        <p>
          AI may write the short summary of your routine. It cannot choose or add products. We check its text
          against the product facts and replace it with a standard summary if anything does not match.
        </p>
        <h2>What this is not</h2>
        <p>
          This is not medical advice and cannot assess a skin condition. Scores compare products with your
          stated preferences. They do not predict results.
        </p>
        <Link href="/assessment" className="button mt-8">Find my routine</Link>
      </article>
    </div>
  );
}
