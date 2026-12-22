export type Item = {
  product_id: string;
  name: string;
  brand: string;
  category: string;
  texture: string;
  price_cents: number;
  score: number;
  score_breakdown: Record<string, number>;
  reasons: string[];
  evidence_level: string;
  ingredients: string[];
  protein_encapsulated: boolean;
  is_demo: boolean;
  seller_type: "affiliate" | "first_party";
  purchasable: boolean;
  source_url: string | null;
};

export type Recommendation = {
  id: string;
  assessment_id: string;
  created_at: string;
  algorithm_version: string;
  explanation: string;
  explanation_mode: string;
  total_cents: number;
  budget_cents: number;
  excluded_counts: Record<string, number>;
  items: Item[];
};

export type Options = {
  ingredients: { slug: string; name: string; aliases: string[] }[];
  ingredient_groups: string[];
  algorithm_version: string;
  ranking_weights: Record<string, number>;
  demo_catalog: boolean;
  checkout_enabled: boolean;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

function readable(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { field?: string; message?: string }) =>
        [d.field?.replaceAll("_", " "), d.message].filter(Boolean).join(": "),
      )
      .join(". ");
  }
  if (detail && typeof detail === "object" && "errors" in detail) {
    return (detail.errors as string[]).join("\n");
  }
  return "Something went wrong. Please try again.";
}

export async function request<T>(
  url: string,
  options: { method?: string; body?: unknown; headers?: Record<string, string> } = {},
): Promise<T> {
  const isForm = options.body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(url, {
      method: options.method ?? (options.body ? "POST" : "GET"),
      headers: {
        ...(options.body && !isForm ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
      body: isForm ? (options.body as FormData) : options.body ? JSON.stringify(options.body) : undefined,
    });
  } catch {
    throw new ApiError("We could not reach the server. Check your connection and try again.", 0);
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(readable(data?.detail), response.status);
  return data as T;
}

export const money = (cents: number | null | undefined) =>
  cents == null
    ? "–"
    : (cents / 100).toLocaleString("en-US", {
        style: "currency",
        currency: "USD",
        minimumFractionDigits: cents % 100 ? 2 : 0,
      });

export const words = (value: string) => {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};
