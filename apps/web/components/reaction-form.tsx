"use client";

import { useState } from "react";
import { request } from "@/lib/api";
import { useSavedRoutines } from "@/lib/browser";
import { useSubmit } from "./use-submit";

export function ReactionForm() {
  const saved = useSavedRoutines()?.[0];
  const { pending, error, done, submit } = useSubmit();
  const [message, setMessage] = useState("");

  if (done) return <p role="status" className="notice mt-6">{message}</p>;
  return (
    <form
      className="mt-8 space-y-6"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const linked = saved && form.get("link") === "on";
        submit(async () => {
          const result = await request<{ message: string }>("/api/v1/reactions", {
            headers: linked ? { "X-Assessment-Token": saved.token } : {},
            body: {
              description: form.get("description"),
              contact_email: form.get("email") || null,
              batch_code: form.get("batch") || null,
              serious: form.get("serious") === "on",
              assessment_id: linked ? saved.id : null,
            },
          });
          setMessage(result.message);
        });
      }}
    >
      <div>
        <label htmlFor="description" className="mb-1 block font-medium">Which product, and what happened?</label>
        <textarea id="description" name="description" required maxLength={4000} rows={6} className="field" />
      </div>
      <label className="flex gap-3">
        <input type="checkbox" name="serious" className="mt-1 size-5 accent-bottle" />
        <span>
          This was serious. For example, I needed medical care, or I had an infection, significant hair loss
          or a lasting change to my appearance.
        </span>
      </label>
      <div>
        <label htmlFor="batch" className="mb-1 block font-medium">Batch code from the package (optional)</label>
        <input id="batch" name="batch" maxLength={64} className="field max-w-sm" />
      </div>
      <div>
        <label htmlFor="email" className="mb-1 block font-medium">Email, if we may contact you (optional)</label>
        <input id="email" name="email" type="email" autoComplete="email" className="field max-w-sm" />
      </div>
      {saved && (
        <label className="flex gap-3">
          <input type="checkbox" name="link" defaultChecked className="mt-1 size-5 accent-bottle" />
          Include my latest routine with this report
        </label>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      <button className="button" disabled={pending}>{pending ? "Sending…" : "Send to a person"}</button>
    </form>
  );
}
