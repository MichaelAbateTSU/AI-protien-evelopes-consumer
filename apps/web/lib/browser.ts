"use client";

import { useMemo, useSyncExternalStore } from "react";
import { request } from "./api";

const ROUTINES = "routines";
const listeners = new Set<() => void>();

export type SavedRoutine = { id: string; token: string; created: string };

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

function parse(raw: string | null): SavedRoutine[] {
  try {
    const value = raw ? JSON.parse(raw) : [];
    return Array.isArray(value) ? value.filter((r) => r?.id && r?.token) : [];
  } catch {
    return [];
  }
}

function update(change: (routines: SavedRoutine[]) => SavedRoutine[]) {
  localStorage.setItem(ROUTINES, JSON.stringify(change(parse(localStorage.getItem(ROUTINES)))));
  listeners.forEach((listener) => listener());
}

/** Every token is kept: losing one would leave a routine the customer could never delete. */
export const addRoutine = (routine: SavedRoutine) => update((all) => [routine, ...all]);
export const removeRoutine = (id: string) => update((all) => all.filter((r) => r.id !== id));

/** Newest first. undefined while server-rendering. */
export function useSavedRoutines(): SavedRoutine[] | undefined {
  const raw = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(ROUTINES),
    () => undefined,
  );
  return useMemo(() => (raw === undefined ? undefined : parse(raw)), [raw]);
}

/** Tokens travel in the fragment so they never reach server logs or referrers. */
export function useHashToken(): string | undefined {
  return useSyncExternalStore(
    (listener) => {
      window.addEventListener("hashchange", listener);
      return () => window.removeEventListener("hashchange", listener);
    },
    () => window.location.hash.slice(1),
    () => undefined,
  );
}

export function referralCode(): string | null {
  const incoming = new URLSearchParams(window.location.search).get("ref");
  if (incoming && /^[a-z0-9][a-z0-9-]{1,62}$/.test(incoming)) {
    sessionStorage.setItem("ref", incoming);
  }
  return sessionStorage.getItem("ref");
}

/** First-party funnel counts only: a random per-tab ID, never answers. */
export function track(name: string, extra: { duration_seconds?: number } = {}) {
  let session = sessionStorage.getItem("session");
  if (!session) {
    session = crypto.randomUUID();
    sessionStorage.setItem("session", session);
  }
  const body = { session_id: session, name, referral_code: referralCode(), ...extra };
  request("/api/v1/events", { body }).catch(() => undefined);
}
