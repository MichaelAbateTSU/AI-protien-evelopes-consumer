"use client";

import { request } from "@/lib/api";
import { useHashToken } from "@/lib/browser";
import { useSubmit } from "./use-submit";

/** Needs a click because mail scanners open links automatically. */
export function TokenAction(props: { endpoint: string; title: string; button: string; success: string }) {
  const token = useHashToken();
  const { pending, error, done, submit } = useSubmit();
  return (
    <div className="page">
      <h1>{props.title}</h1>
      {done ? (
        <p role="status" className="mt-4 text-lg">{props.success}</p>
      ) : token === "" ? (
        <p className="mt-4">This link is incomplete. Open it from the email again.</p>
      ) : (
        <button
          className="button mt-6"
          disabled={pending || !token}
          onClick={() => submit(() => request(props.endpoint, { body: { token } }))}
        >
          {props.button}
        </button>
      )}
      {error && <p role="alert" className="error mt-4">{error}</p>}
    </div>
  );
}
