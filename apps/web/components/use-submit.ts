"use client";

import { useState } from "react";

/** Shared pending/error/done state for forms and buttons. */
export function useSubmit() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(action: () => Promise<unknown>) {
    setPending(true);
    setError(null);
    try {
      await action();
      setDone(true);
      return true;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Something went wrong. Please try again.");
      return false;
    } finally {
      setPending(false);
    }
  }
  return { pending, error, done, submit };
}
