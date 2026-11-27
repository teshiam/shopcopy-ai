from typing import Any

import httpx

LIST_QUERY = """
query Products($first: Int!) {
  products(first: $first) {
    nodes { id title vendor productType tags descriptionHtml }
  }
}
"""

UPDATE_MUTATION = """
mutation ProductUpdate($product: ProductUpdateInput!) {
  productUpdate(product: $product) {
    product { id }
    userErrors { field message }
  }
}
"""

TAGS_ADD_MUTATION = """
mutation TagsAdd($id: ID!, $tags: [String!]!) {
  tagsAdd(id: $id, tags: $tags) {
    node { id }
    userErrors { field message }
  }
}
"""


class ShopifyError(RuntimeError):
    pass


class ShopifyClient:
    def __init__(
        self,
        store: str,
        token: str,
        api_version: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        host = store.strip().removeprefix("https://").removeprefix("http://").rstrip("/")
        self.url = f"https://{host}/admin/api/{api_version}/graphql.json"
        self._client = httpx.Client(
            headers={"X-Shopify-Access-Token": token, "Content-Type": "application/json"},
            timeout=20,
            transport=transport,
        )

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        try:
            res = self._client.post(self.url, json={"query": query, "variables": variables})
        except httpx.HTTPError as exc:
            raise ShopifyError(f"Could not reach Shopify: {exc}") from exc
        if res.status_code in (401, 403):
            raise ShopifyError(
                "Shopify rejected the access token (check scopes: read_products, write_products)."
            )
        if res.status_code >= 400:
            raise ShopifyError(f"Shopify returned HTTP {res.status_code}.")
        body = res.json()
        if body.get("errors"):
            raise ShopifyError(f"Shopify GraphQL error: {body['errors']}")
        return body["data"]

    @staticmethod
    def _raise_user_errors(payload: dict[str, Any]) -> None:
        errors = payload.get("userErrors") or []
        if errors:
            raise ShopifyError("; ".join(e["message"] for e in errors))

    def list_products(self, limit: int = 50) -> list[dict[str, Any]]:
        data = self._graphql(LIST_QUERY, {"first": limit})
        return [
            {
                "title": n["title"],
                "vendor": n.get("vendor") or "",
                "product_type": n.get("productType") or "",
                "tags": n.get("tags") or [],
                "body_html": n.get("descriptionHtml") or "",
                "attributes": {},
                "shopify_gid": n["id"],
            }
            for n in data["products"]["nodes"]
        ]

    def update_product(
        self, gid: str, body_html: str, seo_title: str, seo_description: str, tags: list[str]
    ) -> None:
        data = self._graphql(
            UPDATE_MUTATION,
            {
                "product": {
                    "id": gid,
                    "descriptionHtml": body_html,
                    "seo": {"title": seo_title, "description": seo_description},
                }
            },
        )
        self._raise_user_errors(data["productUpdate"])
        # tagsAdd only adds, so existing tags are never overwritten.
        if tags:
            data = self._graphql(TAGS_ADD_MUTATION, {"id": gid, "tags": tags})
            self._raise_user_errors(data["tagsAdd"])
