import json
import sqlite3
from typing import Any

from .db import connect
from .models import BrandVoice

JSON_COLUMNS = {"tags", "attributes", "generated", "warnings"}
UPDATABLE = {
    "title", "vendor", "product_type", "tags", "body_html", "attributes",
    "shopify_gid", "status", "generated", "warnings", "error",
}  # fmt: skip


def _to_product(row: sqlite3.Row) -> dict[str, Any]:
    product = dict(row)
    for col in JSON_COLUMNS:
        product[col] = json.loads(product[col]) if product[col] else None
    product["tags"] = product["tags"] or []
    product["attributes"] = product["attributes"] or {}
    product["warnings"] = product["warnings"] or []
    return product


def insert_products(items: list[dict[str, Any]], source: str) -> list[int]:
    ids: list[int] = []
    with connect() as conn:
        for item in items:
            cur = conn.execute(
                "INSERT INTO products (title, vendor, product_type, tags, body_html, attributes,"
                " source, shopify_gid) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    item["title"],
                    item.get("vendor", ""),
                    item.get("product_type", ""),
                    json.dumps(item.get("tags", [])),
                    item.get("body_html", ""),
                    json.dumps(item.get("attributes", {})),
                    source,
                    item.get("shopify_gid"),
                ),
            )
            ids.append(cur.lastrowid)
    return ids


def list_products() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM products ORDER BY id").fetchall()
    return [_to_product(r) for r in rows]


def get_product(product_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return _to_product(row) if row else None


def update_product(product_id: int, **fields: Any) -> None:
    unknown = set(fields) - UPDATABLE
    if unknown:
        raise ValueError(f"Cannot update columns: {sorted(unknown)}")
    if not fields:
        return
    values = [
        json.dumps(v) if k in JSON_COLUMNS and v is not None else v for k, v in fields.items()
    ]
    assignments = ", ".join(f"{k} = ?" for k in fields)
    with connect() as conn:
        conn.execute(
            f"UPDATE products SET {assignments}, updated_at = datetime('now') WHERE id = ?",
            (*values, product_id),
        )


def delete_product(product_id: int) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM products WHERE id = ?", (product_id,)).rowcount > 0


def delete_all_products() -> int:
    with connect() as conn:
        return conn.execute("DELETE FROM products").rowcount


def get_voice() -> BrandVoice:
    with connect() as conn:
        row = conn.execute("SELECT data FROM brand_voice WHERE id = 1").fetchone()
    return BrandVoice.model_validate_json(row["data"]) if row else BrandVoice()


def set_voice(voice: BrandVoice) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO brand_voice (id, data) VALUES (1, ?) "
            "ON CONFLICT(id) DO UPDATE SET data = excluded.data",
            (voice.model_dump_json(),),
        )
