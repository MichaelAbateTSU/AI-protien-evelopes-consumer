"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { money, request, words } from "@/lib/api";
import { ActionButton, admin, choices, Form, Problem, Section, Table, useAdmin, type Field } from "./kit";

type Row = Record<string, unknown>;
type Issue = { rule: string; match: string };

const reviewer: Field = { name: "reviewer", label: "Your name", required: true };
const percent = (value: unknown) => (value == null ? "–" : `${Math.round(Number(value) * 1000) / 10}%`);
const text = (value: unknown) => (value == null || value === "" ? "–" : String(value));
const flags = (issues: Issue[]) =>
  issues.length ? (
    <ul className="text-alarm">
      {issues.map((i, n) => <li key={n}>{words(i.rule)}: “{i.match}”</li>)}
    </ul>
  ) : (
    "None"
  );

const TABS: Record<string, () => ReactNode> = {
  Overview,
  Safety,
  Orders,
  Catalog,
  Evidence,
  Claims,
  Marketing,
  Campaigns,
  Suppliers,
  Stock,
  Insights,
  Economics,
};

export function AdminApp() {
  const router = useRouter();
  const [tab, setTab] = useState("Overview");
  const Current = TABS[tab]!;
  return (
    <div className="page !max-w-[84rem] space-y-6">
      <div className="flex items-center justify-between gap-4">
        <h1 className="!text-3xl">Operations</h1>
        <button
          className="button button-quiet button-small"
          onClick={async () => {
            await request("/api/admin-session", { method: "DELETE" });
            router.refresh();
          }}
        >
          Sign out
        </button>
      </div>
      <nav aria-label="Admin sections" className="flex flex-wrap gap-2">
        {Object.keys(TABS).map((name) => (
          <button
            key={name}
            aria-current={tab === name ? "page" : undefined}
            className={`button button-small ${tab === name ? "" : "button-quiet"}`}
            onClick={() => setTab(name)}
          >
            {name}
          </button>
        ))}
      </nav>
      <Current />
    </div>
  );
}

function Overview() {
  const { data, error, reload } = useAdmin<{
    funnel: Record<string, number | null>;
    repeat_purchases: Record<string, number | null>;
    decision_gates: Row[];
    needs_review: Record<string, number>;
    latest_evaluation: { passed: boolean; cases: number; created_at: string; metrics: Row } | null;
  }>("overview");
  if (error) return <Problem message={error} />;
  if (!data) return <p>Loading…</p>;
  const evaluation = data.latest_evaluation;
  return (
    <div className="space-y-10">
      <Section title="Waiting for you">
        <dl className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {Object.entries(data.needs_review).map(([name, count]) => (
            <div key={name} className="card">
              <dt className="text-sm text-muted">{words(name)}</dt>
              <dd className="text-2xl font-bold tabular-nums">{count}</dd>
            </div>
          ))}
        </dl>
      </Section>
      <Section title="Stop or continue" intro="The plan’s decision rules. Each stays undecided until it has enough data.">
        <Table
          head={["Rule", "Status", "Now", "Target", "Sample", "If it fails"]}
          empty="No rules"
          rows={data.decision_gates.map((g) => [
            text(g.name),
            <strong key="s" className={g.status === "act" ? "text-alarm" : ""}>{words(String(g.status))}</strong>,
            text(g.value),
            text(g.target),
            `${g.sample} of ${g.minimum_sample} needed`,
            text(g.action),
          ])}
        />
      </Section>
      <Section title="Last 30 days">
        <Table
          head={["Measure", "Value"]}
          empty="No activity"
          rows={Object.entries(data.funnel).map(([name, value]) => [
            words(name),
            name.includes("rate") ? percent(value) : text(value),
          ])}
        />
      </Section>
      <Section title="Repeat customers, all time">
        <Table
          head={["Measure", "Value"]}
          empty="No customers"
          rows={Object.entries(data.repeat_purchases).map(([name, value]) => [
            words(name),
            name.includes("rate") ? percent(value) : text(value),
          ])}
        />
      </Section>
      <Section title="Quality checks" intro="Runs 100 synthetic customers plus the claims and AI-output test cases.">
        <p>
          {evaluation
            ? `${evaluation.passed ? "Passed" : "Failed"} on ${new Date(evaluation.created_at).toLocaleString()}`
            : "Not run yet"}
        </p>
        {evaluation && !evaluation.passed && (
          <pre className="card overflow-x-auto text-sm">{JSON.stringify(evaluation.metrics, null, 2)}</pre>
        )}
        <ActionButton
          run={async () => {
            await admin("evaluations", { method: "POST" });
            await reload();
          }}
        >
          Run checks now
        </ActionButton>
      </Section>
    </div>
  );
}

function Safety() {
  const { data, error, reload } = useAdmin<Row[]>("reactions");
  return (
    <Section
      title="Reaction reports"
      intro="Read every report. The internal deadline is 15 business days from receipt. Decide with your regulatory adviser whether a report must go to the FDA; this system does not send it."
    >
      <Problem message={error} />
      {data?.length === 0 && <p className="card text-muted">No reports.</p>}
      {data?.map((r) => (
        <article key={String(r.id)} className="card space-y-3">
          <p>
            <strong>{r.reported_serious ? "Reported as serious" : "Not reported as serious"}</strong>
            {` · ${words(String(r.status))} · Due ${r.review_due} · ${r.contact_email ?? "No contact given"}`}
          </p>
          <p className="whitespace-pre-line">{text(r.description)}</p>
          {r.resolution != null && <p><strong>Outcome:</strong> {text(r.resolution)} ({text(r.reviewer)})</p>}
          {r.status !== "closed" && (
            <Form
              button="Save review"
              fields={[
                reviewer,
                { name: "status", label: "Status", type: "select", required: true, options: choices("in_review", "reported_to_fda", "closed") },
                { name: "resolution", label: "Outcome and reasoning", type: "textarea" },
              ]}
              save={async (body) => {
                await admin(`reactions/${r.id}/review`, { body });
                await reload();
              }}
            />
          )}
        </article>
      ))}
    </Section>
  );
}

function Orders() {
  const { data, error, reload } = useAdmin<Row[]>("orders");
  return (
    <Section
      title="Orders"
      intro="Orders marked “needs attention” are short of stock or have an unexpected amount. Issue refunds in Stripe, then record the reason here."
    >
      <Problem message={error} />
      {data?.length === 0 && <p className="card text-muted">No paid orders yet.</p>}
      {data?.map((o) => {
        const address = o.shipping_address as Record<string, string | null> | null;
        const items = o.items as { name: string; quantity: number }[];
        return (
          <article key={String(o.id)} className="card space-y-3">
            <p>
              <strong>{String(o.id).slice(0, 8).toUpperCase()}</strong>
              {` · ${words(String(o.status))} · ${money(o.subtotal_cents as number)} · ${text(o.email)}`}
              {o.recurring ? " · Recurring" : ""}
            </p>
            <p>{items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</p>
            <p>{address ? Object.values(address).filter(Boolean).join(", ") : "No shipping address"}</p>
            <Form
              button="Update order"
              fields={[
                { name: "status", label: "Status", type: "select", options: [["", "No change"], ...choices("shipped", "refunded", "paid")] },
                { name: "tracking_code", label: "Tracking code", value: o.tracking_code as string },
                {
                  name: "refund_reason", label: "Refund reason", type: "select",
                  options: [["", "None"], ...choices("reaction", "wrong_texture", "not_as_expected", "damaged", "late", "price", "other")],
                },
                { name: "refunded_cents", label: "Amount refunded ($)", type: "dollars" },
              ]}
              save={async (body) => {
                await admin(`orders/${o.id}`, { method: "PATCH", body });
                await reload();
              }}
            />
          </article>
        );
      })}
    </Section>
  );
}

function Catalog() {
  const { data, error, reload } = useAdmin<Row[]>("products");
  const patch = async (id: unknown, body: Row) => {
    await admin(`products/${id}`, { method: "PATCH", body });
    await reload();
  };
  return (
    <Section
      title="Catalog"
      intro="Products with gaps are never recommended. Import a CSV in the format described in docs/catalog.md."
    >
      <Form
        title="Import products"
        button="Import"
        fields={[{ name: "file", label: "CSV file", type: "file", accept: ".csv,text/csv", required: true }]}
        save={async (_values, form) => {
          await admin("products/import", { body: form });
          await reload();
        }}
      />
      <Problem message={error} />
      <Table
        head={["SKU", "Product", "Type", "Price", "Stock", "Gaps", "Capsules", ""]}
        empty="No products yet. Import your first ones."
        rows={data?.map((p) => [
          text(p.sku),
          `${p.name}${p.is_demo ? " (demo)" : ""}`,
          words(String(p.category)),
          money(p.price_cents as number),
          text(p.stock),
          (p.documentation_gaps as string[]).join(", ") || "None",
          words(String(p.encapsulation)),
          <div key="a" className="flex gap-2">
            <ActionButton run={() => patch(p.id, { available: !p.available })}>
              {p.available ? "Hide" : "Show"}
            </ActionButton>
            <ActionButton
              confirm="Have you checked the price, ingredients and source today?"
              run={() => patch(p.id, { verified_today: true })}
            >
              Verified today
            </ActionButton>
          </div>,
        ])}
      />
    </Section>
  );
}

type Source = {
  id: string;
  technology: string;
  source_type: string;
  title: string;
  publisher: string | null;
  url: string;
  published: string | null;
  abstract: string | null;
  ai_summary: string | null;
  evidence_level: string;
  stance: string;
  status: string;
};

function dossierValue(value: unknown): ReactNode {
  if (Array.isArray(value)) {
    return value.map((v) => (typeof v === "string" ? v : String(v.title))).join(", ") || "None";
  }
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return text(value);
}

function Evidence() {
  const { data, error, reload } = useAdmin<Source[]>("evidence");
  const [dossier, setDossier] = useState<Row | null>(null);
  return (
    <Section title="Evidence" intro="Everything arrives unreviewed. Accepting a source does not approve any claim.">
      <div className="grid gap-4 lg:grid-cols-2">
        <Form
          title="Search PubMed"
          button="Search and add"
          fields={[
            { name: "technology", label: "Technology", required: true, value: "Silk protein microcapsules" },
            { name: "query", label: "PubMed query", required: true, value: "silk fibroin microcapsules topical" },
          ]}
          save={async (body) => {
            await admin("research/pubmed", { body });
            await reload();
          }}
        />
        <Form
          title="Technology summary"
          button="Show summary"
          fields={[{ name: "technology", label: "Technology", required: true, value: "Silk protein microcapsules" }]}
          save={async (v) =>
            setDossier(await admin<Row>(`research/dossier?technology=${encodeURIComponent(String(v.technology))}`))
          }
        />
      </div>
      {dossier && (
        <Table
          head={["Field", "Result"]}
          empty=""
          rows={Object.entries(dossier).map(([name, value]) => [words(name), dossierValue(value)])}
        />
      )}
      <Form
        title="Add a source by hand"
        button="Add source"
        fields={[
          { name: "technology", label: "Technology", required: true },
          { name: "source_type", label: "Type", type: "select", required: true, options: choices("supplier", "safety_assessment", "regulatory", "pubmed", "other") },
          { name: "title", label: "Title", required: true },
          { name: "url", label: "Link (https)", type: "url", required: true },
          { name: "publisher", label: "Publisher" },
          { name: "published", label: "Date published" },
          { name: "abstract", label: "Key text", type: "textarea" },
        ]}
        save={async (body) => {
          await admin("evidence", { body });
          await reload();
        }}
      />
      <Problem message={error} />
      {data?.map((s) => (
        <details key={s.id} className="card">
          <summary className="cursor-pointer font-semibold">
            {s.title} <span className="font-normal text-muted">({words(s.status)})</span>
          </summary>
          <div className="mt-3 space-y-3">
            <p className="text-sm">
              <a href={s.url} target="_blank" rel="noopener noreferrer" className="link">{s.url}</a>
              {` · ${s.technology} · ${text(s.publisher)} · ${text(s.published)}`}
            </p>
            {s.ai_summary && <p><strong>AI summary, unchecked:</strong> {s.ai_summary}</p>}
            {s.abstract && <p className="text-sm">{s.abstract}</p>}
            <Form
              button="Save review"
              fields={[
                reviewer,
                { name: "decision", label: "Decision", type: "select", required: true, options: choices("accepted", "rejected") },
                { name: "evidence_level", label: "What was tested", type: "select", required: true, options: choices("finished_product", "ingredient", "supplier", "none") },
                { name: "stance", label: "Finding", type: "select", required: true, value: s.stance, options: choices("supports", "contradicts", "mixed", "unknown") },
              ]}
              save={async (body) => {
                await admin(`evidence/${s.id}/review`, { body });
                await reload();
              }}
            />
          </div>
        </details>
      ))}
    </Section>
  );
}

type ClaimRow = {
  id: string;
  text: string;
  status: string;
  product_id: string | null;
  evidence_ids: string[];
  issues: Issue[];
  review_note: string | null;
};

function Claims() {
  const { data, error, reload } = useAdmin<ClaimRow[]>("claims");
  const evidence = useAdmin<Source[]>("evidence");
  const products = useAdmin<Row[]>("products");
  const accepted = evidence.data?.filter((e) => e.status === "accepted") ?? [];
  const productName = (id: string) => text(products.data?.find((p) => p.id === id)?.name);
  return (
    <Section
      title="Claims"
      intro="A claim can be used only after a person approves it with an accepted source. The wording check catches common problems but is not legal advice."
    >
      <Form
        title="Propose a claim"
        button="Add claim"
        fields={[
          { name: "text", label: "Exact wording", required: true },
          {
            name: "product_id", label: "Product", type: "select",
            options: [["", "General"], ...(products.data ?? []).map((p) => [String(p.id), String(p.name)] as [string, string])],
          },
        ]}
        save={async (body) => {
          await admin("claims", { body });
          await reload();
        }}
      />
      <Problem message={error} />
      {data?.map((c) => (
        <details key={c.id} className="card">
          <summary className="cursor-pointer font-semibold">
            {c.text}{" "}
            <span className="font-normal text-muted">
              ({words(c.status)}{c.product_id ? `, ${productName(c.product_id)}` : ""})
            </span>
          </summary>
          <div className="mt-3 space-y-3">
            <div className="text-sm">Wording problems: {flags(c.issues)}</div>
            <p className="text-sm">Sources attached: {c.evidence_ids.length}. {c.review_note}</p>
            <Form
              button="Save decision"
              fields={[
                reviewer,
                { name: "decision", label: "Decision", type: "select", required: true, options: choices("rejected", "approved") },
                {
                  name: "evidence", label: "Supporting source", type: "select",
                  options: [["", "Keep current"], ...accepted.map((e) => [e.id, e.title] as [string, string])],
                },
                { name: "note", label: "Reasoning", type: "textarea" },
              ]}
              save={async ({ evidence: source, ...body }) => {
                const evidence_ids = source ? [...new Set([...c.evidence_ids, String(source)])] : null;
                await admin(`claims/${c.id}/review`, { body: { ...body, evidence_ids } });
                await reload();
              }}
            />
          </div>
        </details>
      ))}
    </Section>
  );
}

type Draft = {
  id: string;
  format: string;
  topic: string;
  content: string;
  generated_by: string;
  issues: Issue[];
  status: string;
};

function Marketing() {
  const { data, error, reload } = useAdmin<Draft[]>("marketing/drafts");
  return (
    <Section title="Marketing drafts" intro="Nothing is published from here. Approve a draft, then post it yourself.">
      <Form
        title="New draft"
        button="Create draft"
        fields={[
          { name: "format", label: "Format", type: "select", required: true, options: choices("landing_page", "short_video", "email", "search_ad", "educational_post") },
          { name: "topic", label: "Topic", required: true },
          { name: "sponsored", label: "A creator or partner is paid for this", type: "checkbox" },
        ]}
        save={async (body) => {
          await admin("marketing/drafts", { body });
          await reload();
        }}
      />
      <Problem message={error} />
      {data?.map((d) => (
        <details key={d.id} className="card" open={d.status === "draft"}>
          <summary className="cursor-pointer font-semibold">
            {d.topic}{" "}
            <span className="font-normal text-muted">
              ({words(d.format)}, {words(d.status)}, written by {d.generated_by === "ai" ? "AI" : "template"})
            </span>
          </summary>
          <div className="mt-3 space-y-3">
            <div className="text-sm">Wording problems: {flags(d.issues)}</div>
            <Form
              button="Save decision"
              fields={[
                { name: "content", label: "Text", type: "textarea", value: d.content, required: true },
                reviewer,
                { name: "decision", label: "Decision", type: "select", required: true, options: choices("approved", "rejected") },
              ]}
              save={async (body) => {
                // A refused approval still saves the edited text and its new flags.
                await admin(`marketing/drafts/${d.id}/review`, { body }).finally(reload);
              }}
            />
          </div>
        </details>
      ))}
    </Section>
  );
}

function Campaigns() {
  const { data, error, reload } = useAdmin<Row[]>("campaigns");
  return (
    <Section title="Campaigns" intro="Give each barbershop, creator or ad its own code and link to yoursite.com/?ref=code.">
      <Form
        title="New campaign"
        button="Create campaign"
        fields={[
          { name: "name", label: "Name", required: true },
          { name: "channel", label: "Channel", type: "select", required: true, options: choices("organic", "barbershop", "creator", "search", "social_ads", "email") },
          { name: "referral_code", label: "Code (lowercase, numbers, dashes)", required: true },
          { name: "budget_cents", label: "Budget ($)", type: "dollars", required: true, value: 0 },
          { name: "sponsored", label: "Paid partnership", type: "checkbox" },
        ]}
        save={async (body) => {
          await admin("campaigns", { body });
          await reload();
        }}
      />
      <Problem message={error} />
      <Table
        head={["Campaign", "Code", "Assessments", "Clicks", "Purchases", "Spent", "Cost per purchase", "Total spent ($)"]}
        empty="No campaigns yet."
        rows={data?.map((c) => [
          `${c.name} (${words(String(c.channel))})`,
          text(c.referral_code),
          text(c.assessments),
          text(c.clicks),
          text(c.purchases),
          `${money(c.spend_cents as number)} of ${money(c.budget_cents as number)}`,
          money(c.cost_per_purchase_cents as number | null),
          <Spend key="s" id={String(c.id)} value={Number(c.spend_cents)} done={reload} />,
        ])}
      />
      <Form
        title="Record an affiliate sale"
        button="Save sale"
        fields={[
          { name: "network_reference", label: "Reference from the network", required: true },
          { name: "click_id", label: "Click ID from the report", required: true },
          { name: "sale_cents", label: "Sale ($)", type: "dollars", required: true },
          { name: "commission_cents", label: "Commission ($)", type: "dollars", required: true },
          { name: "status", label: "Status", type: "select", required: true, options: choices("approved", "pending", "reversed") },
        ]}
        save={async (body) => {
          await admin("affiliate-conversions", { method: "PUT", body });
          await reload();
        }}
      />
    </Section>
  );
}

function Spend({ id, value, done }: { id: string; value: number; done: () => Promise<unknown> }) {
  const [amount, setAmount] = useState(String(value / 100));
  return (
    <div className="flex items-start gap-2">
      <input
        aria-label="Total spent in dollars"
        type="number"
        min={0}
        step="0.01"
        className="field !min-h-9 w-24"
        value={amount}
        onChange={(e) => setAmount(e.target.value)}
      />
      <ActionButton
        run={async () => {
          const spend_cents = Math.round(Number(amount) * 100);
          await admin(`campaigns/${id}/spend`, { method: "PUT", body: { spend_cents } });
          await done();
        }}
      >
        Save
      </ActionButton>
    </div>
  );
}

const CHECKLIST = [
  "ingredient_transparency",
  "stability_documentation",
  "microbiological_testing",
  "safety_substantiation",
  "batch_traceability",
  "recall_procedure",
  "liability_insurance",
  "facility_registration",
  "formula_ownership_agreed",
  "sample_evaluated",
  "cosmetic_availability",
  "shell_is_protein",
  "finished_product_data",
];

type SupplierRow = {
  id: string;
  name: string;
  website: string | null;
  status: string;
  minimum_order_units: number | null;
  unit_cost_cents: number | null;
  lead_time_days: number | null;
  notes: string | null;
  checklist: Record<string, boolean>;
  missing_documents: string[];
};

const supplierFields = (s?: SupplierRow): Field[] => [
  { name: "name", label: "Company", required: true, value: s?.name },
  { name: "website", label: "Website (https)", type: "url", value: s?.website },
  { name: "status", label: "Status", type: "select", required: true, value: s?.status, options: choices("contacted", "in_discussion", "sampling", "shortlisted", "active", "rejected") },
  { name: "minimum_order_units", label: "Minimum order (units)", type: "number", value: s?.minimum_order_units },
  { name: "unit_cost_cents", label: "Cost per unit ($)", type: "dollars", value: s?.unit_cost_cents == null ? null : s.unit_cost_cents / 100 },
  { name: "lead_time_days", label: "Lead time (days)", type: "number", value: s?.lead_time_days },
  ...CHECKLIST.map((name): Field => ({ name, label: words(name), type: "checkbox", value: s?.checklist[name] })),
  { name: "notes", label: "Notes", type: "textarea", value: s?.notes },
];

function Suppliers() {
  const { data, error, reload } = useAdmin<SupplierRow[]>("suppliers");
  const save = (path: string, method: string) => async (values: Row) => {
    const checklist = Object.fromEntries(CHECKLIST.map((c) => [c, values[c]]));
    const rest = Object.fromEntries(Object.entries(values).filter(([k]) => !CHECKLIST.includes(k)));
    await admin(path, { method, body: { ...rest, checklist } });
    await reload();
  };
  return (
    <Section
      title="Suppliers"
      intro="Tick a document only when you hold a copy. Suppliers cannot be shortlisted until the core documents are in. Best documented appear first."
    >
      <Problem message={error} />
      {data?.map((s) => (
        <details key={s.id} className="card">
          <summary className="cursor-pointer font-semibold">
            {s.name}{" "}
            <span className="font-normal text-muted">
              ({words(s.status)}, {money(s.unit_cost_cents)} per unit, minimum {text(s.minimum_order_units)},{" "}
              {s.missing_documents.length} core documents missing)
            </span>
          </summary>
          <div className="mt-3">
            <Form
              key={JSON.stringify(s)}
              button="Save supplier"
              fields={supplierFields(s)}
              save={save(`suppliers/${s.id}`, "PUT")}
            />
          </div>
        </details>
      ))}
      <Form title="Add a supplier" button="Add supplier" fields={supplierFields()} save={save("suppliers", "POST")} />
    </Section>
  );
}

type AffectedOrder = { order_id: string; email: string | null; sent: boolean };

function Stock() {
  const { data, error, reload } = useAdmin<Row[]>("batches");
  const products = useAdmin<Row[]>("products");
  const suppliers = useAdmin<Row[]>("suppliers");
  const [recalled, setRecalled] = useState<AffectedOrder[] | null>(null);
  const label = (rows: Row[] | null, id: unknown) => text(rows?.find((r) => r.id === id)?.name);
  const pairs = (rows: Row[]) => rows.map((r) => [String(r.id), String(r.name)] as [string, string]);
  const own = products.data?.filter((p) => p.seller_type === "first_party") ?? [];

  async function setStatus(id: unknown, status: string) {
    const result = await admin<{ affected_orders: AffectedOrder[] }>(`batches/${id}/status`, {
      method: "PUT",
      body: { status },
    });
    if (status === "recalled") setRecalled(result.affected_orders);
    await reload();
  }

  return (
    <Section title="Stock" intro="New batches start in quarantine. Only released batches that have not expired can be sold.">
      <Problem message={error} />
      {recalled && (
        <div role="status" className="notice">
          <strong>Batch recalled. Orders affected: {recalled.length}</strong>
          <ul>
            {recalled.map((o) => (
              <li key={o.order_id}>
                {o.order_id}, {text(o.email)}: {o.sent ? "already sent, contact the customer" : "not sent, needs new stock"}
              </li>
            ))}
          </ul>
        </div>
      )}
      <Table
        head={["Batch", "Product", "Supplier", "Expires", "Available", "Status", ""]}
        empty="No batches yet."
        rows={data?.map((b) => [
          text(b.batch_code),
          label(products.data, b.product_id),
          label(suppliers.data, b.supplier_id),
          text(b.expires_on),
          text(b.quantity_available),
          words(String(b.status)),
          b.status === "recalled" ? "" : (
            <div key="a" className="flex gap-2">
              {b.status === "quarantined" ? (
                <ActionButton run={() => setStatus(b.id, "released")}>Release</ActionButton>
              ) : (
                <ActionButton run={() => setStatus(b.id, "quarantined")}>Quarantine</ActionButton>
              )}
              <ActionButton confirm="Recall this batch? This cannot be undone." run={() => setStatus(b.id, "recalled")}>
                Recall
              </ActionButton>
            </div>
          ),
        ])}
      />
      {own.length > 0 && suppliers.data && (
        <Form
          title="Record a batch"
          button="Add batch"
          fields={[
            { name: "product_id", label: "Product", type: "select", required: true, options: pairs(own) },
            { name: "supplier_id", label: "Supplier", type: "select", required: true, options: pairs(suppliers.data) },
            { name: "batch_code", label: "Batch code", required: true },
            { name: "quantity", label: "Units", type: "number", required: true },
            { name: "manufactured_on", label: "Made on", type: "date", required: true },
            { name: "expires_on", label: "Expires on", type: "date", required: true },
          ]}
          save={async (body) => {
            await admin("batches", { body });
            await reload();
          }}
        />
      )}
    </Section>
  );
}

const INSIGHT_GROUPS = [
  "goals",
  "textures",
  "frustrations",
  "avoided_ingredients",
  "blocking_filters_when_no_match",
  "feedback_reasons",
  "refund_reasons",
];

function Insights() {
  const { data, error } = useAdmin<
    Row & {
      opportunities: Row[];
      minimum_group_size: number;
      explanation_experiment: Record<string, { ratings: number; average: number }>;
    }
  >("insights");
  if (error) return <Problem message={error} />;
  if (!data) return <p>Loading…</p>;
  return (
    <Section
      title="Customer insights"
      intro={`Based on ${data.assessments} assessments. ${percent(data.no_match_rate)} found no match. Groups smaller than ${data.minimum_group_size} are hidden to protect privacy.`}
    >
      <h3>Where demand outruns the catalog</h3>
      <Table
        head={["Texture", "Price per step", "Fragrance-free", "People", "Matching moisturizers", "People per product"]}
        empty="Not enough assessments yet."
        rows={data.opportunities.map((o) => [
          words(String(o.texture)),
          text(o.price_per_step),
          o.fragrance_free ? "Required" : "Not required",
          text(o.people),
          text(o.matching_products),
          text(o.people_per_product),
        ])}
      />
      <h3>AI summary against standard summary</h3>
      <Table
        head={["Version", "Ratings", "Average out of 5"]}
        empty="Not enough ratings yet."
        rows={Object.entries(data.explanation_experiment).map(([arm, r]) => [words(arm), r.ratings, r.average])}
      />
      <div className="grid gap-6 md:grid-cols-2">
        {INSIGHT_GROUPS.map((name) => (
          <div key={name}>
            <h3 className="mb-2">{words(name)}</h3>
            <Table
              head={["Answer", "People"]}
              empty="Not enough data yet."
              rows={Object.entries(data[name] as Record<string, number>).map(([k, n]) => [words(k), n])}
            />
          </div>
        ))}
      </div>
    </Section>
  );
}

type EconomicsResult = {
  payment_processing_cents: number;
  contribution_before_acquisition_cents: number;
  first_order_contribution_cents: number;
  monthly_revenue_cents: number;
  monthly_contribution_cents: number;
  monthly_after_fixed_cents: number;
  break_even_orders: number | null;
  acquisition_sensitivity: { acquisition_cents: number; first_order_contribution_cents: number }[];
};

const NOT_MONEY = ["new_customer_percent", "monthly_orders"];

function Economics() {
  const [result, setResult] = useState<EconomicsResult | null>(null);
  const [inputs, setInputs] = useState<Record<string, string>>({
    price: "59",
    product: "16",
    packaging: "3",
    shipping: "6",
    fulfillment: "3",
    returns: "3",
    software: "0.50",
    acquisition: "18",
    monthly_fixed: "220",
    new_customer_percent: "40",
    monthly_orders: "100",
  });

  async function calculate() {
    const body = Object.fromEntries(
      Object.entries(inputs).map(([k, v]) =>
        NOT_MONEY.includes(k) ? [k, Number(v)] : [`${k}_cents`, Math.round(Number(v) * 100)],
      ),
    );
    setResult(await admin<EconomicsResult>("economics", { body }));
  }

  return (
    <Section
      title="Unit economics"
      intro="Starts from the plan’s assumptions. Replace them with real quotes. Results are arithmetic, not a forecast, and leave out tax and salaries."
    >
      <div className="card grid gap-4 sm:grid-cols-3 lg:grid-cols-4">
        {Object.entries(inputs).map(([name, value]) => (
          <label key={name} className="block text-sm font-medium">
            <span className="mb-1 block">{words(name)}{NOT_MONEY.includes(name) ? "" : " ($)"}</span>
            <input
              type="number"
              min={0}
              step={name === "monthly_orders" ? 1 : "0.01"}
              className="field"
              value={value}
              onChange={(e) => setInputs((i) => ({ ...i, [name]: e.target.value }))}
            />
          </label>
        ))}
        <div className="self-end"><ActionButton run={calculate}>Calculate</ActionButton></div>
      </div>
      {result && (
        <div className="grid gap-4 md:grid-cols-2">
          <Table
            head={["Result", "Value"]}
            empty=""
            rows={[
              ["Payment processing (2.9% + $0.30)", money(result.payment_processing_cents)],
              ["Contribution per order before acquisition", money(result.contribution_before_acquisition_cents)],
              ["Contribution from a new customer’s first order", money(result.first_order_contribution_cents)],
              ["Monthly revenue", money(result.monthly_revenue_cents)],
              ["Monthly contribution after acquisition", money(result.monthly_contribution_cents)],
              ["After fixed costs", money(result.monthly_after_fixed_cents)],
              ["Orders to break even each month", result.break_even_orders ?? "Never at these costs"],
            ]}
          />
          <Table
            head={["Cost to win a customer", "First-order contribution"]}
            empty=""
            rows={result.acquisition_sensitivity.map((r) => [
              money(r.acquisition_cents),
              money(r.first_order_contribution_cents),
            ])}
          />
        </div>
      )}
    </Section>
  );
}
