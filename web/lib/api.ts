export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Status = "pending" | "generating" | "generated" | "approved" | "pushed" | "error";

export type ProductCopy = {
  description_html: string;
  seo_title: string;
  meta_description: string;
  bullet_points: string[];
  alt_text: string;
  tags: string[];
};

export type Product = {
  id: number;
  title: string;
  vendor: string;
  product_type: string;
  tags: string[];
  body_html: string;
  attributes: Record<string, string>;
  source: string;
  shopify_gid: string | null;
  status: Status;
  generated: ProductCopy | null;
  warnings: string[];
  error: string | null;
  updated_at: string;
};

export type BrandVoice = {
  name: string;
  tone: string;
  audience: string;
  banned_words: string[];
  notes: string;
};

export type Health = {
  status: string;
  llm_provider: "template" | "openai_compatible" | "anthropic";
  llm_model: string;
  shopify_configured: boolean;
};

export const LIMITS = { seo_title: 60, meta_description: 155, alt_text: 125 } as const;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { cache: "no-store", ...init });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") message = body.detail;
    } catch {
      // keep the generic message
    }
    throw new Error(message);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const getHealth = () => request<Health>("/health");
export const listProducts = () => request<Product[]>("/products");
export const loadSample = () => request<{ imported: number }>("/products/sample", { method: "POST" });
export const importShopify = () =>
  request<{ imported: number }>("/products/import-shopify", { method: "POST" });
export const clearProducts = () => request<void>("/products", { method: "DELETE" });
export const deleteProduct = (id: number) => request<void>(`/products/${id}`, { method: "DELETE" });
export const generate = (ids?: number[]) =>
  request<{ queued: number }>("/products/generate", json("POST", { ids: ids ?? null }));
export const saveCopy = (id: number, copy: ProductCopy) =>
  request<Product>(`/products/${id}/copy`, json("PUT", copy));
export const setStatus = (id: number, status: "generated" | "approved") =>
  request<Product>(`/products/${id}/status`, json("POST", { status }));
export const pushProduct = (id: number) =>
  request<Product>(`/products/${id}/push`, { method: "POST" });
export const getVoice = () => request<BrandVoice>("/brand-voice");
export const putVoice = (voice: BrandVoice) => request<BrandVoice>("/brand-voice", json("PUT", voice));

export function importCsv(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<{ imported: number }>("/products/import-csv", { method: "POST", body: form });
}

export async function downloadExport(): Promise<void> {
  const res = await fetch(`${API_URL}/export.csv`);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Export failed");
  }
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = "shopcopy-export.csv";
  link.click();
  URL.revokeObjectURL(url);
}
