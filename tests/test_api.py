import csv
import io

import httpx

from app import main
from app.shopify import ShopifyClient


def _load_sample(client) -> list[dict]:
    assert client.post("/products/sample").json()["imported"] == 8
    return client.get("/products").json()


def test_health_reports_mode(client):
    body = client.get("/health").json()
    assert body["llm_provider"] == "template" and body["shopify_configured"] is False


def test_sample_load_is_idempotent(client):
    _load_sample(client)
    assert client.post("/products/sample").json()["imported"] == 0


def test_csv_import_validates_input(client):
    ok = client.post("/products/import-csv", files={"file": ("p.csv", b"title\nMug\n", "text/csv")})
    assert ok.json() == {"imported": 1}
    bad = client.post("/products/import-csv", files={"file": ("p.csv", b"vendor\nx\n", "text/csv")})
    assert bad.status_code == 422


def test_generate_review_approve_export_flow(client):
    products = _load_sample(client)
    assert all(p["status"] == "pending" for p in products)

    res = client.post("/products/generate", json={})
    assert res.status_code == 202 and res.json()["queued"] == 8
    products = client.get("/products").json()  # background task has completed
    assert all(p["status"] == "generated" and p["generated"] for p in products)

    first = products[0]
    assert client.get("/export.csv").status_code == 409  # nothing approved yet
    approved = client.post(f"/products/{first['id']}/status", json={"status": "approved"})
    assert approved.json()["status"] == "approved"

    exported = list(csv.DictReader(io.StringIO(client.get("/export.csv").text)))
    assert len(exported) == 1 and exported[0]["Title"] == first["title"]


def test_editing_copy_requires_reapproval_and_relints(client):
    _load_sample(client)
    client.post("/products/generate", json={})
    product = client.get("/products").json()[0]
    client.post(f"/products/{product['id']}/status", json={"status": "approved"})

    edited = {**product["generated"], "seo_title": "x" * 90}
    res = client.put(f"/products/{product['id']}/copy", json=edited).json()
    assert res["status"] == "generated"
    assert any("SEO title" in w for w in res["warnings"])


def test_cannot_approve_before_generating(client):
    _load_sample(client)
    pid = client.get("/products").json()[0]["id"]
    assert client.post(f"/products/{pid}/status", json={"status": "approved"}).status_code == 409


def test_brand_voice_banned_words_are_linted_on_generation(client):
    client.put("/brand-voice", json={"name": "T", "tone": "x", "banned_words": ["oak"]})
    _load_sample(client)
    client.post("/products/generate", json={})
    table = next(p for p in client.get("/products").json() if "Oak" in p["title"])
    assert any('banned word "oak"' in w for w in table["warnings"])


def test_push_requires_config_and_shopify_origin(client):
    _load_sample(client)
    client.post("/products/generate", json={})
    pid = client.get("/products").json()[0]["id"]
    client.post(f"/products/{pid}/status", json={"status": "approved"})
    assert client.post(f"/products/{pid}/push").status_code == 409  # Shopify not configured


def test_import_and_push_with_mock_shopify(client, monkeypatch):
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        payload = json.loads(request.content)
        sent.append(payload["query"])
        if "products(first" in payload["query"]:
            node = {"id": "gid://shopify/Product/9", "title": "Mug", "vendor": "V",
                    "productType": "Cup", "tags": [], "descriptionHtml": ""}  # fmt: skip
            return httpx.Response(200, json={"data": {"products": {"nodes": [node]}}})
        key = "productUpdate" if "productUpdate" in payload["query"] else "tagsAdd"
        return httpx.Response(200, json={"data": {key: {"userErrors": []}}})

    shop = ShopifyClient("s.myshopify.com", "t", "2026-10", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(main, "_shopify", lambda: shop)

    assert client.post("/products/import-shopify").json() == {"imported": 1}
    assert client.post("/products/import-shopify").json() == {"imported": 0}  # no duplicates

    pid = client.get("/products").json()[0]["id"]
    client.post("/products/generate", json={"ids": [pid]})
    client.post(f"/products/{pid}/status", json={"status": "approved"})
    pushed = client.post(f"/products/{pid}/push")
    assert pushed.json()["status"] == "pushed"
    assert any("productUpdate" in q for q in sent)


def test_delete_endpoints(client):
    _load_sample(client)
    pid = client.get("/products").json()[0]["id"]
    assert client.delete(f"/products/{pid}").status_code == 204
    assert client.delete(f"/products/{pid}").status_code == 404
    client.delete("/products")
    assert client.get("/products").json() == []
