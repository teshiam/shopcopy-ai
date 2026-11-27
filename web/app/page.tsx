"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ProductDetail from "@/components/ProductDetail";
import ProductList from "@/components/ProductList";
import VoiceDialog from "@/components/VoiceDialog";
import {
  clearProducts, deleteProduct, downloadExport, generate, getHealth, getVoice, importCsv,
  importShopify, listProducts, loadSample, pushProduct, putVoice, saveCopy, setStatus,
  type BrandVoice, type Health, type Product, type ProductCopy,
} from "@/lib/api";

export default function Home() {
  const [products, setProducts] = useState<Product[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [voice, setVoice] = useState<BrandVoice | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [offline, setOffline] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ kind: "error" | "info"; text: string } | null>(null);
  const [voiceOpen, setVoiceOpen] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [h, p] = await Promise.all([getHealth(), listProducts()]);
      setHealth(h);
      setProducts(p);
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }, []);

  useEffect(() => {
    void refresh();
    getVoice().then(setVoice).catch(() => undefined);
  }, [refresh]);

  // Poll while the server is generating copy in the background.
  const generating = products.some((p) => p.status === "generating");
  useEffect(() => {
    if (!generating) return;
    const timer = setInterval(() => void refresh(), 1200);
    return () => clearInterval(timer);
  }, [generating, refresh]);

  useEffect(() => {
    if (selectedId === null && products.length > 0) setSelectedId(products[0].id);
    if (selectedId !== null && !products.some((p) => p.id === selectedId)) {
      setSelectedId(products[0]?.id ?? null);
    }
  }, [products, selectedId]);

  async function run(action: () => Promise<unknown>, info?: (result: never) => string) {
    setBusy(true);
    setMessage(null);
    try {
      const result = await action();
      if (info) setMessage({ kind: "info", text: info(result as never) });
      await refresh();
    } catch (err) {
      setMessage({ kind: "error", text: err instanceof Error ? err.message : "Something went wrong" });
    } finally {
      setBusy(false);
    }
  }

  const pending = products.filter((p) => p.status === "pending" || p.status === "error").length;
  const approved = products.filter((p) => p.status === "approved" || p.status === "pushed").length;
  const selected = products.find((p) => p.id === selectedId) ?? null;
  const freeMode = health?.llm_provider === "template";

  const modeLabel = offline
    ? "API offline"
    : !health ? "Connecting…"
    : freeMode ? "Free mode · template copy"
    : `LLM · ${health.llm_model}`;

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden="true">S</span>
          <span className="brand-name">ShopCopy AI</span>
          <span className={`status${offline ? " status-off" : ""}`}><span className="dot" />{modeLabel}</span>
        </div>
        <div className="toolbar">
          <input ref={fileRef} type="file" accept=".csv" hidden
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) void run(() => importCsv(file), (r: { imported: number }) => `Imported ${r.imported} products.`);
            }} />
          <button type="button" className="btn" disabled={busy || offline} onClick={() => fileRef.current?.click()}>Import CSV</button>
          {health?.shopify_configured && (
            <button type="button" className="btn" disabled={busy}
              onClick={() => run(importShopify, (r: { imported: number }) => `Imported ${r.imported} products from Shopify.`)}>
              Import from Shopify
            </button>
          )}
          <button type="button" className="btn" disabled={busy || offline} onClick={() => setVoiceOpen(true)}>Brand voice</button>
          <button type="button" className="btn" disabled={busy || approved === 0}
            onClick={() => run(downloadExport)}>Export CSV ({approved})</button>
          <button type="button" className="btn btn-primary" disabled={busy || pending === 0}
            onClick={() => run(() => generate(), (r: { queued: number }) => `Generating copy for ${r.queued} products…`)}>
            Generate {pending > 0 ? `${pending} pending` : "all"}
          </button>
        </div>
      </header>

      {offline && <div className="banner" role="alert">Can&apos;t reach the API. Start it with <code>uvicorn app.main:app --reload</code>.</div>}
      {message && <div className={message.kind === "error" ? "banner" : "banner banner-info"} role="status">{message.text}</div>}

      {products.length === 0 ? (
        <main className="welcome">
          <h1>Write better product pages, faster</h1>
          <p className="muted">
            Import products, generate on-brand descriptions and SEO copy, review every word, then export
            or push to Shopify.{freeMode && " Free mode builds copy from your product attributes, so no API key is needed."}
          </p>
          <div className="welcome-actions">
            <button type="button" className="btn btn-primary" disabled={busy || offline}
              onClick={() => run(loadSample, (r: { imported: number }) => `Loaded ${r.imported} sample products.`)}>
              Load sample products
            </button>
            <button type="button" className="btn" disabled={busy || offline} onClick={() => fileRef.current?.click()}>
              Import your CSV
            </button>
          </div>
          <p className="muted small">CSV needs a <code>title</code> column. Other columns (material, color, features…) become product facts.</p>
        </main>
      ) : (
        <div className="workspace">
          <aside className="sidebar">
            <div className="sidebar-head">
              <span>{products.length} products</span>
              <button type="button" className="link-danger" disabled={busy}
                onClick={() => window.confirm("Remove all products from this workspace?") && run(clearProducts)}>
                Clear all
              </button>
            </div>
            <ProductList products={products} selectedId={selectedId} onSelect={setSelectedId} />
          </aside>
          <main className="panel">
            {selected && (
              <ProductDetail
                key={selected.id}
                product={selected}
                health={health}
                busy={busy}
                onGenerate={(id) => run(() => generate([id]))}
                onSave={(id, copy: ProductCopy) => run(() => saveCopy(id, copy))}
                onApprove={(id, approve) => run(() => setStatus(id, approve ? "approved" : "generated"))}
                onPush={(id) => run(() => pushProduct(id), () => "Pushed to Shopify.")}
                onDelete={(id) => run(() => deleteProduct(id))}
              />
            )}
          </main>
        </div>
      )}

      {voiceOpen && voice && (
        <VoiceDialog voice={voice} freeMode={freeMode}
          onSave={async (v) => { setVoice(await putVoice(v)); }}
          onClose={() => setVoiceOpen(false)} />
      )}
    </div>
  );
}
