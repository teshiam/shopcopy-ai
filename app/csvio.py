import csv
import io
import re
from typing import Any

from .models import ProductCopy

MAX_ROWS = 500

_TITLE = {"title", "name", "product", "product title"}
_VENDOR = {"vendor", "brand"}
_TYPE = {"type", "product_type", "product type", "category"}
_TAGS = {"tags", "tag"}
_BODY = {"body (html)", "body_html", "description", "body"}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "product"


def parse_products_csv(data: bytes) -> list[dict[str, Any]]:
    """Parse a product CSV. Known columns map to fields; every other column becomes an attribute."""
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
    if not reader.fieldnames:
        raise ValueError("The CSV is empty.")
    lookup = {name: name.strip().lower() for name in reader.fieldnames if name}
    if not any(low in _TITLE for low in lookup.values()):
        raise ValueError("The CSV needs a 'title' column.")

    products: list[dict[str, Any]] = []
    for row in reader:
        item: dict[str, Any] = {"title": "", "vendor": "", "product_type": "", "tags": [],
                                "body_html": "", "attributes": {}}  # fmt: skip
        for raw_name, value in row.items():
            if raw_name not in lookup or value is None:
                continue
            value = value.strip()
            name = lookup[raw_name]
            if name in _TITLE:
                item["title"] = value
            elif name in _VENDOR:
                item["vendor"] = value
            elif name in _TYPE:
                item["product_type"] = value
            elif name in _TAGS:
                item["tags"] = [t.strip() for t in value.split(",") if t.strip()]
            elif name in _BODY:
                item["body_html"] = value
            elif value:
                item["attributes"][name] = value
        if item["title"]:
            products.append(item)
        if len(products) > MAX_ROWS:
            raise ValueError(f"Too many rows (limit {MAX_ROWS}).")
    if not products:
        raise ValueError("No products found in the CSV.")
    return products


def full_body_html(copy: ProductCopy) -> str:
    bullets = "".join(f"<li>{b}</li>" for b in copy.bullet_points)
    return copy.description_html + (f"<ul>{bullets}</ul>" if bullets else "")


EXPORT_COLUMNS = [
    "Handle", "Title", "Body (HTML)", "Vendor", "Type", "Tags",
    "SEO Title", "SEO Description", "Image Alt Text",
]  # fmt: skip


def export_products_csv(products: list[dict[str, Any]]) -> str:
    """CSV in Shopify's product-import column format, for products with generated copy."""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=EXPORT_COLUMNS)
    writer.writeheader()
    for p in products:
        copy = ProductCopy.model_validate(p["generated"])
        writer.writerow(
            {
                "Handle": slugify(p["title"]),
                "Title": p["title"],
                "Body (HTML)": full_body_html(copy),
                "Vendor": p["vendor"],
                "Type": p["product_type"],
                "Tags": ", ".join(copy.tags),
                "SEO Title": copy.seo_title,
                "SEO Description": copy.meta_description,
                "Image Alt Text": copy.alt_text,
            }
        )
    return out.getvalue()
