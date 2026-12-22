"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { request, words } from "@/lib/api";
import { useSubmit } from "../use-submit";

export const admin = <T,>(path: string, options?: Parameters<typeof request>[1]) =>
  request<T>(`/api/admin/${path}`, options);

export function useAdmin<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(
    () =>
      admin<T>(path)
        .then((value) => {
          setData(value);
          setError(null);
        })
        .catch((cause: Error) => setError(cause.message)),
    [path],
  );
  useEffect(() => {
    reload();
  }, [reload]);
  return { data, error, reload };
}

export function Section({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  return (
    <section className="space-y-4">
      <div>
        <h2>{title}</h2>
        {intro && <p className="mt-1 max-w-3xl text-muted">{intro}</p>}
      </div>
      {children}
    </section>
  );
}

export function Problem({ message }: { message: string | null }) {
  return message ? <p role="alert" className="error">{message}</p> : null;
}

export function Table({ head, rows, empty }: { head: string[]; rows: ReactNode[][] | undefined; empty: string }) {
  if (!rows) return <p>Loading…</p>;
  if (!rows.length) return <p className="card text-muted">{empty}</p>;
  return (
    <div className="card overflow-x-auto !p-0" tabIndex={0} role="group" aria-label="Table, scrollable">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-line">
            {head.map((h) => (
              <th key={h} scope="col" className="px-3 py-2 whitespace-nowrap">
                {h || <span className="sr-only">Actions</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r} className="border-b border-line align-top last:border-0">
              {row.map((cell, c) => <td key={c} className="px-3 py-2">{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export type Field = {
  name: string;
  label: string;
  type?: "text" | "url" | "number" | "dollars" | "date" | "textarea" | "checkbox" | "select" | "file";
  options?: [string, string][];
  required?: boolean;
  value?: string | number | boolean | null;
  accept?: string;
};

function read(form: FormData, field: Field): unknown {
  const raw = form.get(field.name);
  if (field.type === "checkbox") return raw === "on";
  if (raw === null || raw === "") return null;
  if (field.type === "number") return Number(raw);
  if (field.type === "dollars") return Math.round(Number(raw) * 100);
  return raw;
}

/** Builds a labelled form from field definitions and hands typed values to `save`. */
export function Form({
  fields,
  button,
  save,
  title,
}: {
  fields: Field[];
  button: string;
  save: (values: Record<string, unknown>, form: FormData) => Promise<unknown>;
  title?: string;
}) {
  const { pending, error, submit } = useSubmit();
  return (
    <form
      className="card space-y-4"
      onSubmit={async (event) => {
        event.preventDefault();
        const element = event.currentTarget;
        const form = new FormData(element);
        const values = Object.fromEntries(fields.map((f) => [f.name, read(form, f)]));
        if (await submit(() => save(values, form))) element.reset();
      }}
    >
      {title && <h3>{title}</h3>}
      <div className="grid gap-4 sm:grid-cols-2">
        {fields.map((f) => <FormField key={f.name} field={f} />)}
      </div>
      <Problem message={error} />
      <button className="button" disabled={pending}>{pending ? "Working…" : button}</button>
    </form>
  );
}

function FormField({ field: f }: { field: Field }) {
  const common = { name: f.name, required: f.required, className: "field" };
  if (f.type === "checkbox") {
    return (
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" name={f.name} defaultChecked={Boolean(f.value)} className="size-4 accent-bottle" />
        {f.label}
      </label>
    );
  }
  const value = f.value == null ? undefined : String(f.value);
  const numeric = f.type === "dollars" || f.type === "number";
  return (
    <label className={`block text-sm font-medium ${f.type === "textarea" ? "sm:col-span-2" : ""}`}>
      <span className="mb-1 block">{f.label}{f.required ? "" : " (optional)"}</span>
      {f.type === "textarea" ? (
        <textarea {...common} rows={5} defaultValue={value} />
      ) : f.type === "select" ? (
        <select {...common} defaultValue={value}>
          {f.options!.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
        </select>
      ) : (
        <input
          {...common}
          type={f.type === "dollars" ? "number" : (f.type ?? "text")}
          step={f.type === "dollars" ? "0.01" : undefined}
          min={numeric ? 0 : undefined}
          accept={f.accept}
          defaultValue={value}
        />
      )}
    </label>
  );
}

export function ActionButton({
  children,
  run,
  confirm,
}: {
  children: ReactNode;
  run: () => Promise<unknown>;
  confirm?: string;
}) {
  const { pending, error, submit } = useSubmit();
  return (
    <div className="inline-block">
      <button
        type="button"
        className="button button-quiet button-small whitespace-nowrap"
        disabled={pending}
        onClick={() => {
          if (!confirm || window.confirm(confirm)) submit(run);
        }}
      >
        {children}
      </button>
      <Problem message={error} />
    </div>
  );
}

export const choices = (...values: string[]) => values.map((v) => [v, words(v)] as [string, string]);
