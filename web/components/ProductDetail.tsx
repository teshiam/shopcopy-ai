"use client";

import { useEffect, useMemo, useState } from "react";
import { LIMITS, type Health, type Product, type ProductCopy } from "@/lib/api";
import { StatusPill } from "./ProductList";

type Props = {
  product: Product;
  health: Health | null;
  busy: boolean;
  onGenerate: (id: number) => void;
  onSave: (id: number, copy: ProductCopy) => void;
  onApprove: (id: number, approve: boolean) => void;
  onPush: (id: number) => void;
  onDelete: (id: number) => void;
};

function Counter({ value, max }: { value: string; max: number }) {
  const over = value.length > max;
  return <span className={`counter${over ? " counter-over" : ""}`}>{value.length}/{max}</span>;
}

function slugify(text: string) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

const sameCopy = (a: ProductCopy, b: ProductCopy) => JSON.stringify(a) === JSON.stringify(b);

export default function ProductDetail({
  product, health, busy, onGenerate, onSave, onApprove, onPush, onDelete,
}: Props) {
  const [draft, setDraft] = useState<ProductCopy | null>(product.generated);

  // Reset the editor when a different product is selected or fresh copy arrives from the server.
  useEffect(() => {
    setDraft(product.generated);
  }, [product.id, product.generated]);

  const dirty = useMemo(
    () => !!draft && !!product.generated && !sameCopy(draft, product.generated),
    [draft, product.generated],
  );

  const generating = product.status === "generating";
  const canPush =
    !!health?.shopify_configured && !!product.shopify_gid && product.status === "approved" && !dirty;
  const patch = (changes: Partial<ProductCopy>) => draft && setDraft({ ...draft, ...changes });

  return (
    <article className="detail">
      <header className="detail-head">
        <div>
          <h2>{product.title}</h2>
          <p className="muted">
            {[product.vendor, product.product_type].filter(Boolean).join(" · ") || "No vendor"} ·{" "}
            {product.source}
          </p>
        </div>
        <StatusPill status={product.status} />
      </header>

      {product.error && <div className="inline-error" role="alert">{product.error}</div>}

      <div className="columns">
        <section className="card">
          <h3>Current</h3>
          {product.body_html ? (
            <iframe title="Current description" sandbox="" srcDoc={product.body_html} className="preview" />
          ) : (
            <p className="muted">No description yet.</p>
          )}
          {Object.keys(product.attributes).length > 0 && (
            <dl className="attrs">
              {Object.entries(product.attributes).map(([k, v]) => (
                <div key={k}>
                  <dt>{k.replace(/_/g, " ")}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          )}
          {product.tags.length > 0 && (
            <p className="tags">{product.tags.map((t) => <span key={t} className="tag">{t}</span>)}</p>
          )}
        </section>

        <section className="card card-main">
          <h3>Generated copy</h3>
          {!draft ? (
            <div className="placeholder">
              <p className="muted">{generating ? "Writing copy…" : "No copy generated yet."}</p>
              <button
                type="button" className="btn btn-primary"
                disabled={generating || busy} onClick={() => onGenerate(product.id)}
              >
                Generate copy
              </button>
            </div>
          ) : (
            <>
              {product.warnings.length > 0 && (
                <ul className="warnings" aria-label="Warnings">
                  {product.warnings.map((w) => <li key={w}>{w}</li>)}
                </ul>
              )}

              <div className="serp" aria-label="Search result preview">
                <span className="serp-url">yourstore.com › products › {slugify(product.title)}</span>
                <span className="serp-title">{draft.seo_title || product.title}</span>
                <span className="serp-desc">{draft.meta_description}</span>
              </div>

              <label>
                <span className="label-row">SEO title <Counter value={draft.seo_title} max={LIMITS.seo_title} /></span>
                <input value={draft.seo_title} onChange={(e) => patch({ seo_title: e.target.value })} />
              </label>
              <label>
                <span className="label-row">Meta description <Counter value={draft.meta_description} max={LIMITS.meta_description} /></span>
                <textarea rows={2} value={draft.meta_description} onChange={(e) => patch({ meta_description: e.target.value })} />
              </label>
              <label>
                Description (HTML)
                <textarea rows={6} value={draft.description_html} onChange={(e) => patch({ description_html: e.target.value })} />
              </label>
              <iframe title="Description preview" sandbox="" srcDoc={draft.description_html} className="preview" />
              <label>
                Bullet points (one per line)
                <textarea rows={4} value={draft.bullet_points.join("\n")}
                  onChange={(e) => patch({ bullet_points: e.target.value.split("\n") })} />
              </label>
              <label>
                <span className="label-row">Image alt text <Counter value={draft.alt_text} max={LIMITS.alt_text} /></span>
                <input value={draft.alt_text} onChange={(e) => patch({ alt_text: e.target.value })} />
              </label>
              <label>
                Tags (comma-separated)
                <input value={draft.tags.join(", ")}
                  onChange={(e) => patch({ tags: e.target.value.split(",").map((t) => t.trim()).filter(Boolean) })} />
              </label>

              <div className="actions">
                <button type="button" className="btn" disabled={generating || busy} onClick={() => onGenerate(product.id)}>
                  Regenerate
                </button>
                {dirty && (
                  <button type="button" className="btn btn-primary" disabled={busy}
                    onClick={() => onSave(product.id, { ...draft, bullet_points: draft.bullet_points.filter((b) => b.trim()) })}>
                    Save changes
                  </button>
                )}
                {product.status === "approved" || product.status === "pushed" ? (
                  <button type="button" className="btn" disabled={busy} onClick={() => onApprove(product.id, false)}>
                    Revoke approval
                  </button>
                ) : (
                  <button type="button" className="btn btn-ok" disabled={busy || dirty || generating} onClick={() => onApprove(product.id, true)}>
                    Approve
                  </button>
                )}
                {canPush && (
                  <button type="button" className="btn btn-primary" disabled={busy}
                    onClick={() => window.confirm("Update this product in your live Shopify store?") && onPush(product.id)}>
                    Push to Shopify
                  </button>
                )}
              </div>
              {dirty && <p className="muted small">Save your edits before approving.</p>}
            </>
          )}
        </section>
      </div>

      <footer className="detail-foot">
        <button type="button" className="link-danger" onClick={() => onDelete(product.id)}>
          Remove product
        </button>
      </footer>
    </article>
  );
}
