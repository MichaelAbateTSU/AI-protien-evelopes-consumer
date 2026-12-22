"use client";

import { useRouter } from "next/navigation";
import { request } from "@/lib/api";
import { useSubmit } from "../use-submit";

export function AdminLogin() {
  const router = useRouter();
  const { pending, error, submit } = useSubmit();
  return (
    <form
      className="page max-w-md space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        const key = new FormData(event.currentTarget).get("key");
        submit(async () => {
          await request("/api/admin-session", { body: { key } });
          router.refresh();
        });
      }}
    >
      <h1>Operator sign in</h1>
      <label htmlFor="key" className="block font-medium">Operator key</label>
      <input id="key" name="key" type="password" required autoComplete="current-password" className="field" />
      {error && <p role="alert" className="error">{error}</p>}
      <button className="button" disabled={pending}>Sign in</button>
    </form>
  );
}
