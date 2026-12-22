"use client";

import { useEffect, useState } from "react";
import { money, request, type Recommendation } from "@/lib/api";
import { authHeaders, supabase } from "@/lib/supabase";
import { useSubmit } from "./use-submit";

type Me = { email: string; routines: Recommendation[] };

export function Account() {
  const [signedIn, setSignedIn] = useState<boolean | null>(null);

  useEffect(() => {
    if (!supabase) return;
    const { data } = supabase.auth.onAuthStateChange((_event, session) => setSignedIn(Boolean(session)));
    return () => data.subscription.unsubscribe();
  }, []);

  if (!supabase) {
    return (
      <div className="page">
        <h1>Accounts are not available yet</h1>
        <p className="mt-3 max-w-xl">You do not need one. Your routine is kept in this browser.</p>
      </div>
    );
  }
  if (signedIn === null) return <p className="page">Loading…</p>;
  return signedIn ? <SignedIn /> : <SignIn />;
}

function SignIn() {
  const { pending, error, done, submit } = useSubmit();
  return (
    <div className="page max-w-xl">
      <h1>Sign in or create an account</h1>
      {done ? (
        <p role="status" className="notice mt-6">Check your inbox for a sign-in link.</p>
      ) : (
        <form
          className="mt-6 space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            const email = String(new FormData(event.currentTarget).get("email"));
            submit(async () => {
              const { error: failure } = await supabase!.auth.signInWithOtp({
                email,
                options: { emailRedirectTo: `${window.location.origin}/account` },
              });
              if (failure) throw failure;
            });
          }}
        >
          <label htmlFor="email" className="block font-medium">Email address</label>
          <input id="email" name="email" type="email" required autoComplete="email" className="field" />
          {error && <p role="alert" className="error">{error}</p>}
          <button className="button" disabled={pending}>Email me a link</button>
        </form>
      )}
    </div>
  );
}

function SignedIn() {
  const [me, setMe] = useState<Me | null>(null);
  const [loadError, setLoadError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const { pending, error, submit } = useSubmit();

  useEffect(() => {
    authHeaders()
      .then((headers) => request<Me>("/api/v1/me", { headers }))
      .then(setMe)
      .catch((cause: Error) => setLoadError(cause.message));
  }, []);

  async function download() {
    const data = await request("/api/v1/me/export", { headers: await authHeaders() });
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    Object.assign(document.createElement("a"), { href: url, download: "my-account.json" }).click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="page space-y-6">
      <h1>Your account</h1>
      {loadError && <p role="alert" className="error">{loadError}</p>}
      {me && <p>{me.email}</p>}
      <h2>Saved routines</h2>
      {me?.routines.length === 0 && <p>None yet. Open My routine and choose “Save to my account”.</p>}
      <ul className="grid gap-4 md:grid-cols-2">
        {me?.routines.map((r) => (
          <li key={r.id} className="card">
            <h3>{new Date(r.created_at).toLocaleDateString()}, {money(r.total_cents)}</h3>
            <ul className="mt-2 list-disc pl-5">
              {r.items.map((i) => <li key={i.product_id}>{i.name}</li>)}
            </ul>
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="flex flex-wrap gap-3">
        <button className="button button-quiet" onClick={() => supabase!.auth.signOut()}>Sign out</button>
        <button className="button button-quiet" disabled={pending} onClick={() => submit(download)}>Download my data</button>
        <button
          className={confirming ? "button border-alarm bg-alarm" : "button button-quiet"}
          disabled={pending}
          onClick={() => {
            if (!confirming) return setConfirming(true);
            submit(async () => {
              await request("/api/v1/me", { method: "DELETE", headers: await authHeaders() });
              await supabase!.auth.signOut();
            });
          }}
        >
          {confirming ? "Yes, delete my data permanently" : "Delete my data"}
        </button>
      </div>
    </div>
  );
}
