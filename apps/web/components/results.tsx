"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, money, request, words, type Item, type Recommendation } from "@/lib/api";
import { removeRoutine, useSavedRoutines, type SavedRoutine } from "@/lib/browser";
import { authHeaders, supabase } from "@/lib/supabase";
import { EmailForm } from "./email-form";
import { useSubmit } from "./use-submit";

const EVIDENCE: Record<string, string> = {
  finished_product: "Tested as a finished product",
  ingredient: "Evidence for its ingredients only",
  supplier: "Supplier information only",
  none: "No evidence on file",
};
const FACTORS: Record<string, string> = {
  preference: "Goal and skin feel",
  budget: "Price against budget",
  evidence: "Evidence",
  texture: "Texture",
  simplicity: "Fits your schedule",
  satisfaction: "Buyer ratings",
};
const EXCLUSIONS: Record<string, string> = {
  over_budget: "cost more than your budget",
  contains_fragrance: "contain fragrance",
  excluded_ingredient: "contain something you avoid",
  already_owned: "are a type you already have",
  not_needed: "are for shaving",
  unavailable: "are unavailable",
  incomplete_documentation: "have incomplete or old paperwork",
  requires_professional_guidance: "need professional guidance",
};

export function Results() {
  const all = useSavedRoutines();
  const [selected, setSelected] = useState("");
  if (all === undefined) return <p className="page">Loading your routine…</p>;
  const saved = all.find((r) => r.id === selected) ?? all[0];
  if (!saved) {
    return (
      <div className="page">
        <h1>No routine here yet</h1>
        <p className="mt-3 max-w-xl text-muted">
          Routines are kept in the browser you used to create them.
        </p>
        <Link href="/assessment" className="button mt-6">Find my routine</Link>
      </div>
    );
  }
  return (
    <>
      {all.length > 1 && (
        <div className="page !pb-0">
          <label htmlFor="saved" className="mb-1 block text-sm font-medium">
            You have {all.length} routines in this browser
          </label>
          <select
            id="saved"
            className="field max-w-sm"
            value={saved.id}
            onChange={(event) => setSelected(event.target.value)}
          >
            {all.map((r, index) => (
              <option key={r.id} value={r.id}>
                {new Date(r.created).toLocaleString()}{index === 0 ? " (latest)" : ""}
              </option>
            ))}
          </select>
        </div>
      )}
      <Routine key={saved.id} saved={saved} />
    </>
  );
}

function Routine({ saved }: { saved: SavedRoutine }) {
  const [routine, setRoutine] = useState<Recommendation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const headers = { "X-Assessment-Token": saved.token };
  const base = `/api/v1/assessments/${saved.id}`;

  useEffect(() => {
    let active = true;
    request<Recommendation[]>(`/api/v1/assessments/${saved.id}`, {
      headers: { "X-Assessment-Token": saved.token },
    })
      .then((all) => active && setRoutine(all[0] ?? null))
      .catch((cause: Error) => {
        if (cause instanceof ApiError && cause.status === 404) removeRoutine(saved.id);
        else if (active) setError(cause.message);
      });
    return () => {
      active = false;
    };
  }, [saved.id, saved.token]);

  if (error) return <p role="alert" className="page"><span className="error block">{error}</span></p>;
  if (!routine) return <p className="page">Loading your routine…</p>;

  const excluded = Object.entries(routine.excluded_counts).sort((a, b) => b[1] - a[1]);
  const ownItems = routine.items.filter((i) => i.seller_type === "first_party" && i.purchasable);

  return (
    <div className="page space-y-10">
      <header>
        <h1>{routine.items.length ? "Your routine" : "We found nothing that fits"}</h1>
        <p className="mt-3 max-w-2xl text-lg">{routine.explanation}</p>
        {routine.explanation_mode === "ai" && (
          <p className="mt-1 text-sm text-muted">Summary written by AI and checked against product facts.</p>
        )}
        {routine.items.some((i) => i.is_demo) && (
          <p className="notice mt-4">
            This is a demonstration. The products, brands and prices are fictional.
          </p>
        )}
      </header>

      {routine.items.length > 0 && (
        <section aria-label="Products">
          <p className="mb-4 text-sm text-muted">
            Links marked “paid link” may earn us a commission. That does not affect these picks.
          </p>
          <ol className="grid gap-5 lg:grid-cols-3">
            {routine.items.map((item, index) => (
              <Product key={item.product_id} item={item} step={index + 1} recommendation={routine.id} />
            ))}
          </ol>
          <p className="mt-4 text-lg">
            <strong>{money(routine.total_cents)}</strong> in total, from a budget of{" "}
            {money(routine.budget_cents)}. Prices can change on the seller’s site.
          </p>
        </section>
      )}

      {ownItems.length > 0 && <Checkout items={ownItems} saved={saved} />}

      {excluded.length > 0 && (
        <details className="card">
          <summary className="cursor-pointer font-semibold">What we ruled out</summary>
          <ul className="mt-3 list-disc pl-5">
            {excluded.map(([reason, count]) => (
              <li key={reason}>{count} {EXCLUSIONS[reason] ?? words(reason)}</li>
            ))}
          </ul>
        </details>
      )}

      <div className="grid gap-5 md:grid-cols-2">
        {routine.items.length > 0 && (
          <FeedbackForm url={`${base}/feedback`} headers={headers} items={routine.items} />
        )}
        <section className="card">
          <h2>Check in with me later</h2>
          <p className="mt-1 text-muted">Two emails: one after two weeks and one after a month.</p>
          <EmailForm endpoint={`${base}/reminders`} button="Email me" headers={headers} />
        </section>
      </div>

      <DataControls id={saved.id} base={base} headers={headers} />
    </div>
  );
}

function Product({ item, step, recommendation }: { item: Item; step: number; recommendation: string }) {
  return (
    <li className="card flex flex-col">
      <p className="text-sm text-muted">{step}. {words(item.category)}</p>
      <h2 className="mt-1 !text-xl">{item.name}</h2>
      <p className="text-muted">{item.brand}, {money(item.price_cents)}</p>
      <ul className="mt-4 list-disc space-y-1 pl-5">
        {item.reasons.map((reason) => <li key={reason}>{reason}</li>)}
      </ul>
      <p className="mt-4 text-sm"><strong>Evidence:</strong> {EVIDENCE[item.evidence_level]}</p>
      {item.protein_encapsulated && (
        <p className="mt-1 text-sm">
          Uses protein-based capsules, according to the supplier. That does not mean it works better.
        </p>
      )}
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-medium">Score and ingredients</summary>
        <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1">
          {Object.entries(item.score_breakdown).map(([name, value]) => (
            <div key={name} className="contents">
              <dt>{FACTORS[name] ?? name}</dt>
              <dd className="text-right tabular-nums">{Math.round(value * 100)}%</dd>
            </div>
          ))}
          <dt className="border-t border-line pt-1 font-semibold">Weighted score</dt>
          <dd className="border-t border-line pt-1 text-right font-semibold tabular-nums">
            {Math.round(item.score * 100)}%
          </dd>
        </dl>
        <p className="mt-3 text-muted">{item.ingredients.join(", ")}</p>
      </details>
      {item.seller_type === "affiliate" && item.purchasable && (
        <a
          className="button mt-5"
          href={`/api/v1/out/${item.product_id}?r=${recommendation}`}
          target="_blank"
          rel="sponsored nofollow noopener"
        >
          View at seller (paid link)
        </a>
      )}
      {!item.purchasable && <p className="mt-5 text-sm text-muted">Not available to buy right now.</p>}
    </li>
  );
}

function Checkout({ items, saved }: { items: Item[]; saved: SavedRoutine }) {
  const { pending, error, submit } = useSubmit();
  return (
    <form
      className="card space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const interval = Number(form.get("interval"));
        submit(async () => {
          const { url } = await request<{ url: string }>("/api/v1/checkout", {
            headers: { "X-Assessment-Token": saved.token, ...(await authHeaders()) },
            body: {
              items: form.getAll("product").map((product_id) => ({ product_id })),
              interval_days: interval || null,
              marketing_consent: form.get("marketing") === "on",
              assessment_id: saved.id,
            },
          });
          window.location.assign(url);
        });
      }}
    >
      <h2>Order from us</h2>
      {items.map((item) => (
        <label key={item.product_id} className="choice">
          <input type="checkbox" name="product" value={item.product_id} defaultChecked />
          {item.name}, {money(item.price_cents)}
        </label>
      ))}
      <div>
        <label htmlFor="interval" className="mb-1 block font-medium">How often?</label>
        <select id="interval" name="interval" className="field max-w-sm">
          <option value="0">Just once</option>
          <option value="30">Every 30 days until I cancel</option>
          <option value="45">Every 45 days until I cancel</option>
          <option value="60">Every 60 days until I cancel</option>
        </select>
        <p className="mt-1 text-sm text-muted">
          Recurring orders charge your card each time. We email you a link to skip, change or cancel.
        </p>
      </div>
      <label className="flex gap-2 text-sm">
        <input type="checkbox" name="marketing" className="mt-1 size-4 accent-bottle" />
        Also email me tips and refill reminders. Optional.
      </label>
      {error && <p role="alert" className="error">{error}</p>}
      <button className="button" disabled={pending}>{pending ? "Opening checkout…" : "Go to checkout"}</button>
    </form>
  );
}

function FeedbackForm({ url, headers, items }: { url: string; headers: Record<string, string>; items: Item[] }) {
  const { pending, error, done, submit } = useSubmit();
  return (
    <form
      className="card space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        const element = event.currentTarget;
        const form = new FormData(element);
        submit(async () => {
          await request(url, {
            headers,
            body: {
              product_id: form.get("product") || null,
              rating: Number(form.get("rating")),
              reason: form.get("reason") || null,
            },
          });
          element.reset();
        });
      }}
    >
      <h2>Is this a good match?</h2>
      <div>
        <label htmlFor="rated" className="mb-1 block text-sm font-medium">What are you rating?</label>
        <select id="rated" name="product" className="field">
          <option value="">The whole routine</option>
          {items.map((item) => <option key={item.product_id} value={item.product_id}>{item.name}</option>)}
        </select>
      </div>
      <fieldset>
        <legend className="mb-2 text-sm text-muted">1 is poor, 5 is great</legend>
        <div className="flex flex-wrap gap-2">
          {[1, 2, 3, 4, 5].map((n) => (
            <label key={n} className="choice">
              <input type="radio" name="rating" value={n} required /> {n}
            </label>
          ))}
        </div>
      </fieldset>
      <div>
        <label htmlFor="reason" className="mb-1 block text-sm font-medium">Main reason (optional)</label>
        <select id="reason" name="reason" className="field">
          <option value="">Choose one</option>
          <option value="great_match">It fits what I want</option>
          <option value="too_expensive">Too expensive</option>
          <option value="wrong_texture">Wrong texture</option>
          <option value="visible_residue">Leaves a residue</option>
          <option value="fragrance">Fragrance</option>
          <option value="confusing">Confusing</option>
          <option value="not_needed">I do not need it</option>
          <option value="other">Something else</option>
        </select>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {done && !error && <p role="status">Your rating is saved. You can rate something else too.</p>}
      <button className="button" disabled={pending}>Send rating</button>
      <p className="text-sm">
        Had a reaction? <Link className="link" href="/report-reaction">Tell a person</Link> instead.
      </p>
    </form>
  );
}

function DataControls({ id, base, headers }: { id: string; base: string; headers: Record<string, string> }) {
  const router = useRouter();
  const { pending, error, submit } = useSubmit();
  const [confirming, setConfirming] = useState(false);
  const [note, setNote] = useState("");

  async function download() {
    const data = await request(`${base}/export`, { headers });
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    Object.assign(document.createElement("a"), { href: url, download: "my-routine.json" }).click();
    URL.revokeObjectURL(url);
  }

  async function save() {
    const auth = await authHeaders();
    if (!auth.Authorization) return router.push("/account");
    await request(`${base}/claim`, { method: "POST", headers: { ...headers, ...auth } });
    setNote("Saved to your account.");
  }

  return (
    <section>
      <h2>Your data</h2>
      <div className="mt-3 flex flex-wrap gap-3">
        <Link href="/assessment" className="button button-quiet">Change my answers</Link>
        {supabase && (
          <button className="button button-quiet" disabled={pending} onClick={() => submit(save)}>
            Save to my account
          </button>
        )}
        <button className="button button-quiet" disabled={pending} onClick={() => submit(download)}>
          Download
        </button>
        {confirming ? (
          <>
            <button
              className="button border-alarm bg-alarm"
              disabled={pending}
              onClick={() =>
                submit(async () => {
                  await request(base, { method: "DELETE", headers });
                  removeRoutine(id);
                })
              }
            >
              Yes, delete it permanently
            </button>
            <button className="button button-quiet" onClick={() => setConfirming(false)}>Keep it</button>
          </>
        ) : (
          <button className="button button-quiet" onClick={() => setConfirming(true)}>Delete</button>
        )}
      </div>
      {note && <p role="status" className="mt-3">{note}</p>}
      {error && <p role="alert" className="error mt-3">{error}</p>}
    </section>
  );
}
