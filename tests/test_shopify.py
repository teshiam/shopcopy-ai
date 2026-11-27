import json

import httpx
import pytest

from app.shopify import ShopifyClient, ShopifyError


def _client(handler) -> ShopifyClient:
    return ShopifyClient(
        "https://shop.myshopify.com/", "tok", "2026-10", transport=httpx.MockTransport(handler)
    )


def test_list_products_normalises_nodes_and_sends_token():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["token"] = request.headers["X-Shopify-Access-Token"]
        node = {"id": "gid://shopify/Product/1", "title": "Mug", "vendor": "V",
                "productType": "Cup", "tags": ["a"], "descriptionHtml": "<p>x</p>"}  # fmt: skip
        return httpx.Response(200, json={"data": {"products": {"nodes": [node]}}})

    (product,) = _client(handler).list_products(10)
    assert seen["url"] == "https://shop.myshopify.com/admin/api/2026-10/graphql.json"
    assert seen["token"] == "tok"
    assert product["shopify_gid"] == "gid://shopify/Product/1"
    assert product["product_type"] == "Cup" and product["body_html"] == "<p>x</p>"


def test_update_product_sends_seo_and_adds_tags_without_overwriting():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        calls.append(payload)
        if "productUpdate" in payload["query"]:
            data = {"productUpdate": {"product": {"id": "x"}, "userErrors": []}}
        else:
            data = {"tagsAdd": {"node": {"id": "x"}, "userErrors": []}}
        return httpx.Response(200, json={"data": data})

    _client(handler).update_product("gid://shopify/Product/1", "<p>b</p>", "Title", "Desc", ["t"])
    update, tags = calls
    assert update["variables"]["product"] == {
        "id": "gid://shopify/Product/1",
        "descriptionHtml": "<p>b</p>",
        "seo": {"title": "Title", "description": "Desc"},
    }
    assert "tags" not in update["variables"]["product"]
    assert tags["variables"] == {"id": "gid://shopify/Product/1", "tags": ["t"]}


def test_user_errors_are_raised():
    def handler(request):
        errors = [{"field": ["x"], "message": "Bad"}]
        data = {"productUpdate": {"product": None, "userErrors": errors}}
        return httpx.Response(200, json={"data": data})

    with pytest.raises(ShopifyError, match="Bad"):
        _client(handler).update_product("gid", "b", "t", "d", [])


def test_bad_token_gives_helpful_error():
    with pytest.raises(ShopifyError, match="access token"):
        _client(lambda r: httpx.Response(401, json={})).list_products()
