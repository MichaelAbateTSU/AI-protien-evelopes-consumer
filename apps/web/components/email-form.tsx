"use client";

import { useId } from "react";
import { request } from "@/lib/api";
import { useSubmit } from "./use-submit";

export function EmailForm({
  endpoint,
  button,
  headers,
}: {
  endpoint: string;
  button: string;
  headers?: Record<string, string>;
}) {
  const id = useId();
  const { pending, error, done, submit } = useSubmit();

  if (done) {
    return <p role="status" className="notice mt-3">Check your inbox and confirm your address.</p>;
  }
  return (
    <form
      className="mt-3 space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        submit(() =>
          request(endpoint, {
            headers,
            body: { email: form.get("email"), marketing_consent: form.get("consent") === "on" },
          }),
        );
      }}
    >
      <div>
        <label htmlFor={id} className="mb-1 block text-sm font-medium">Email address</label>
        <input id={id} name="email" type="email" autoComplete="email" required className="field" />
      </div>
      <label className="flex gap-2 text-sm">
        <input type="checkbox" name="consent" required className="mt-1 size-4 accent-bottle" />
        Send me emails about my routine and new products. I can unsubscribe at any time.
      </label>
      {error && <p role="alert" className="error">{error}</p>}
      <button className="button" disabled={pending}>{pending ? "Sending…" : button}</button>
    </form>
  );
}
