import type { Metadata } from "next";
import { Assessment } from "@/components/assessment";
import type { Options } from "@/lib/api";
import { API_URL } from "@/lib/server";

export const metadata: Metadata = { title: "Find my routine" };
export const dynamic = "force-dynamic";

export default async function Page() {
  const options = await fetch(`${API_URL}/api/v1/options`, { cache: "no-store" })
    .then((r) => (r.ok ? (r.json() as Promise<Options>) : null))
    .catch(() => null);
  // Without the ingredient list, exclusions would silently disappear from the form.
  if (!options) {
    return (
      <div className="page">
        <h1>We are having a problem</h1>
        <p className="mt-3">The assessment is unavailable right now. Please try again in a few minutes.</p>
      </div>
    );
  }
  return <Assessment options={options} />;
}
