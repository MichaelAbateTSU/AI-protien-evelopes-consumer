"use client";

import { useEffect, useState } from "react";
import { money, request, words } from "@/lib/api";
import { useHashToken } from "@/lib/browser";
import { useSubmit } from "./use-submit";

type Subscription = {
  status: string;
  interval_days: number;
  items: { product_id: string; name: string; quantity: number; unit_cents: number }[];
};
type ShopProduct = { product_id: string; name: string; price_cents: number };

export function ManageSubscription() {
  const token = useHashToken();
  if (token === undefined) return <p className="page">Loading…</p>;
  if (!token) return <p className="page">This link is incomplete. Open it from the email again.</p>;
  return <Manage key={token} token={token} />;
}

function Manage({ token }: { token: string }) {
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [shop, setShop] = useState<ShopProduct[]>([]);
  const [loadError, setLoadError] = useState("");
  const [note, setNote] = useState("");
  const { pending, error, submit } = useSubmit();

  useEffect(() => {
    request<Subscription>("/api/v1/subscription", { body: { token } })
      .then(setSubscription)
      .catch((cause: Error) => setLoadError(cause.message));
    request<ShopProduct[]>("/api/v1/shop").then(setShop).catch(() => undefined);
  }, [token]);

  if (loadError) return <div className="page"><p role="alert" className="error">{loadError}</p></div>;
  if (!subscription) return <p className="page">Loading…</p>;
  const active = subscription.status === "active";

  function run(action: string, message: (result: { next_charge?: string } | undefined) => string, body = {}) {
    setNote("");
    submit(async () => {
      const result = await request<{ next_charge?: string } | undefined>(`/api/v1/subscription/${action}`, {
        body: { token, ...body },
      });
      setNote(message(result));
      setSubscription(await request<Subscription>("/api/v1/subscription", { body: { token } }));
    });
  }

  return (
    <div className="page max-w-3xl space-y-6">
      <h1>Your recurring delivery</h1>
      <div className="card">
        <p><strong>{words(subscription.status)}</strong>, every {subscription.interval_days} days</p>
        <ul className="mt-2 list-disc pl-5">
          {subscription.items.map((i) => (
            <li key={i.product_id}>{i.quantity} × {i.name}, {money(i.unit_cents)} each</li>
          ))}
        </ul>
        {subscription.status === "canceling" && (
          <p className="mt-3">Canceled. You will not be charged again.</p>
        )}
      </div>
      {note && <p role="status" className="notice">{note}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      {active && (
        <>
          <div className="flex flex-wrap gap-3">
            <button
              className="button"
              disabled={pending}
              onClick={() => run("skip", (r) => `Skipped. Your next charge is on ${r?.next_charge}.`)}
            >
              Skip next delivery
            </button>
            <button
              className="button button-quiet"
              disabled={pending}
              onClick={() => run("cancel", () => "Canceled. You will not be charged again.")}
            >
              Cancel delivery
            </button>
          </div>
          <form
            className="card space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              run("change", () => "Updated. This applies from your next delivery.", {
                interval_days: Number(form.get("interval")),
                items: form.getAll("product").map((product_id) => ({ product_id })),
              });
            }}
          >
            <h2>Change it</h2>
            <fieldset className="space-y-2">
              <legend className="mb-1 font-medium">Products</legend>
              {shop.map((p) => (
                <label key={p.product_id} className="choice">
                  <input
                    type="checkbox"
                    name="product"
                    value={p.product_id}
                    defaultChecked={subscription.items.some((i) => i.product_id === p.product_id)}
                  />
                  {p.name}, {money(p.price_cents)}
                </label>
              ))}
            </fieldset>
            <div>
              <label htmlFor="interval" className="mb-1 block font-medium">Frequency</label>
              <select id="interval" name="interval" defaultValue={subscription.interval_days} className="field max-w-xs">
                <option value="30">Every 30 days</option>
                <option value="45">Every 45 days</option>
                <option value="60">Every 60 days</option>
              </select>
            </div>
            <button className="button" disabled={pending}>Save changes</button>
          </form>
        </>
      )}
    </div>
  );
}
