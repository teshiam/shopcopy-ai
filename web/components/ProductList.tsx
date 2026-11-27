"use client";

import type { Product, Status } from "@/lib/api";

export const STATUS_LABEL: Record<Status, string> = {
  pending: "Not generated",
  generating: "Generating…",
  generated: "Needs review",
  approved: "Approved",
  pushed: "Pushed",
  error: "Failed",
};

export function StatusPill({ status }: { status: Status }) {
  return <span className={`pill pill-${status}`}>{STATUS_LABEL[status]}</span>;
}

type Props = {
  products: Product[];
  selectedId: number | null;
  onSelect: (id: number) => void;
};

export default function ProductList({ products, selectedId, onSelect }: Props) {
  return (
    <ul className="list" aria-label="Products">
      {products.map((p) => (
        <li key={p.id}>
          <button
            type="button"
            className={`item${p.id === selectedId ? " item-active" : ""}`}
            onClick={() => onSelect(p.id)}
          >
            <span className="item-title">{p.title}</span>
            <span className="item-meta">
              {[p.vendor, p.product_type].filter(Boolean).join(" · ") || "No vendor"}
            </span>
            <StatusPill status={p.status} />
          </button>
        </li>
      ))}
    </ul>
  );
}
