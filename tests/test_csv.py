import csv
import io

import pytest

from app.csvio import export_products_csv, parse_products_csv, slugify
from app.models import ProductCopy


def test_parse_maps_known_columns_and_keeps_extras_as_attributes():
    data = b"Title,Vendor,Type,Tags,Material,Color\nOak Table,Northfield,Table,\"a, b\",Oak,\n"
    (item,) = parse_products_csv(data)
    assert item["title"] == "Oak Table"
    assert item["vendor"] == "Northfield" and item["product_type"] == "Table"
    assert item["tags"] == ["a", "b"]
    assert item["attributes"] == {"material": "Oak"}  # empty colour is dropped


def test_parse_accepts_shopify_style_headers_and_bom():
    data = "\ufeffTitle,Body (HTML)\nMug,<p>Nice</p>\n".encode()
    assert parse_products_csv(data)[0]["body_html"] == "<p>Nice</p>"


def test_parse_requires_title_column():
    with pytest.raises(ValueError, match="title"):
        parse_products_csv(b"vendor,color\nx,y\n")


def test_parse_rejects_empty_file():
    with pytest.raises(ValueError):
        parse_products_csv(b"")


def test_export_uses_shopify_columns_and_includes_bullets():
    copy = ProductCopy(
        description_html="<p>Hi</p>", seo_title="T", meta_description="M",
        bullet_points=["One", "Two", "Three"], alt_text="Alt", tags=["a", "b"],
    )  # fmt: skip
    product = {"title": "Oak Table!", "vendor": "N", "product_type": "Table",
               "generated": copy.model_dump()}  # fmt: skip
    rows = list(csv.DictReader(io.StringIO(export_products_csv([product]))))
    assert rows[0]["Handle"] == "oak-table"
    assert rows[0]["SEO Title"] == "T" and rows[0]["Tags"] == "a, b"
    assert "<li>One</li>" in rows[0]["Body (HTML)"]


def test_slugify():
    assert slugify("Fig & Cedar Candle!") == "fig-cedar-candle"
