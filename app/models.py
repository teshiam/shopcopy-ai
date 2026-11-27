from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["pending", "generating", "generated", "approved", "pushed", "error"]


class BrandVoice(BaseModel):
    name: str = "Default"
    tone: str = "Warm, clear and confident. Plain English, no hype."
    audience: str = ""
    banned_words: list[str] = Field(
        default_factory=lambda: ["revolutionary", "game-changing", "cheap", "best-in-class"]
    )
    notes: str = ""


class ProductCopy(BaseModel):
    description_html: str
    seo_title: str
    meta_description: str
    bullet_points: list[str]
    alt_text: str
    tags: list[str]


class ProductOut(BaseModel):
    id: int
    title: str
    vendor: str
    product_type: str
    tags: list[str]
    body_html: str
    attributes: dict[str, str]
    source: str
    shopify_gid: str | None
    status: Status
    generated: ProductCopy | None
    warnings: list[str]
    error: str | None
    updated_at: str


class GenerateRequest(BaseModel):
    ids: list[int] | None = None  # None = every product that is pending or errored


class StatusRequest(BaseModel):
    status: Literal["generated", "approved"]
