from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from . import repo
from .config import settings
from .csvio import export_products_csv, full_body_html, parse_products_csv
from .db import init_db
from .generate import generate_many, lint_copy
from .models import BrandVoice, GenerateRequest, ProductCopy, ProductOut, StatusRequest
from .shopify import ShopifyClient, ShopifyError

SAMPLE_CSV = Path(__file__).parent / "sample_products.csv"
MAX_UPLOAD_BYTES = 2 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="ShopCopy AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _shopify() -> ShopifyClient | None:
    if not (settings.shopify_store and settings.shopify_access_token):
        return None
    return ShopifyClient(
        settings.shopify_store, settings.shopify_access_token, settings.shopify_api_version
    )


def _require_product(product_id: int) -> dict:
    product = repo.get_product(product_id)
    if product is None:
        raise HTTPException(404, "Product not found")
    return product


@app.get("/health")
def health() -> dict[str, str | bool]:
    template = settings.llm_provider == "template"
    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "llm_model": "" if template else settings.llm_model,
        "shopify_configured": _shopify() is not None,
    }


# ------------------------------------------------------------ brand voice
@app.get("/brand-voice", response_model=BrandVoice)
def get_brand_voice() -> BrandVoice:
    return repo.get_voice()


@app.put("/brand-voice", response_model=BrandVoice)
def put_brand_voice(voice: BrandVoice) -> BrandVoice:
    repo.set_voice(voice)
    return voice


# ------------------------------------------------------------ products
@app.get("/products", response_model=list[ProductOut])
def list_products() -> list[dict]:
    return repo.list_products()


@app.post("/products/import-csv")
def import_csv(file: UploadFile) -> dict[str, int]:
    data = file.file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "CSV is larger than 2 MB")
    try:
        items = parse_products_csv(data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"imported": len(repo.insert_products(items, source="csv"))}


@app.post("/products/sample")
def load_sample() -> dict[str, int]:
    existing = {p["title"] for p in repo.list_products()}
    items = [p for p in parse_products_csv(SAMPLE_CSV.read_bytes()) if p["title"] not in existing]
    return {"imported": len(repo.insert_products(items, source="sample"))}


@app.post("/products/import-shopify")
def import_shopify(limit: int = Query(50, ge=1, le=100)) -> dict[str, int]:
    client = _shopify()
    if client is None:
        raise HTTPException(409, "Shopify is not configured (set SHOPIFY_STORE and token).")
    try:
        fetched = client.list_products(limit)
    except ShopifyError as exc:
        raise HTTPException(502, str(exc)) from exc
    known = {p["shopify_gid"] for p in repo.list_products() if p["shopify_gid"]}
    items = [p for p in fetched if p["shopify_gid"] not in known]
    return {"imported": len(repo.insert_products(items, source="shopify"))}


@app.delete("/products", status_code=204)
def clear_products() -> None:
    repo.delete_all_products()


@app.delete("/products/{product_id}", status_code=204)
def remove_product(product_id: int) -> None:
    if not repo.delete_product(product_id):
        raise HTTPException(404, "Product not found")


# ------------------------------------------------------------ generation & review
@app.post("/products/generate", status_code=202)
def generate(req: GenerateRequest, background: BackgroundTasks) -> dict[str, int]:
    products = repo.list_products()
    if req.ids is None:
        targets = [p["id"] for p in products if p["status"] in {"pending", "error"}]
    else:
        valid = {p["id"] for p in products}
        targets = [i for i in req.ids if i in valid]
    for product_id in targets:
        repo.update_product(product_id, status="generating", error=None)
    if targets:
        background.add_task(generate_many, targets)
    return {"queued": len(targets)}


@app.put("/products/{product_id}/copy", response_model=ProductOut)
def edit_copy(product_id: int, copy: ProductCopy) -> dict:
    product = _require_product(product_id)
    if product["status"] == "generating":
        raise HTTPException(409, "Copy is still being generated.")
    repo.update_product(
        product_id,
        generated=copy.model_dump(),
        warnings=lint_copy(copy, repo.get_voice()),
        status="generated",  # any edit needs a fresh approval
    )
    return repo.get_product(product_id)  # type: ignore[return-value]


@app.post("/products/{product_id}/status", response_model=ProductOut)
def set_status(product_id: int, req: StatusRequest) -> dict:
    product = _require_product(product_id)
    if product["generated"] is None:
        raise HTTPException(409, "Generate copy before approving.")
    repo.update_product(product_id, status=req.status)
    return repo.get_product(product_id)  # type: ignore[return-value]


@app.post("/products/{product_id}/push", response_model=ProductOut)
def push_to_shopify(product_id: int) -> dict:
    product = _require_product(product_id)
    client = _shopify()
    if client is None:
        raise HTTPException(409, "Shopify is not configured.")
    if not product["shopify_gid"]:
        raise HTTPException(
            422, "Only products imported from Shopify can be pushed. Use CSV export."
        )
    if product["status"] not in {"approved", "pushed"} or product["generated"] is None:
        raise HTTPException(409, "Approve the copy before pushing.")
    copy = ProductCopy.model_validate(product["generated"])
    try:
        client.update_product(
            product["shopify_gid"],
            body_html=full_body_html(copy),
            seo_title=copy.seo_title,
            seo_description=copy.meta_description,
            tags=copy.tags,
        )
    except ShopifyError as exc:
        raise HTTPException(502, str(exc)) from exc
    repo.update_product(product_id, status="pushed")
    return repo.get_product(product_id)  # type: ignore[return-value]


@app.get("/export.csv")
def export_csv() -> Response:
    ready = [p for p in repo.list_products() if p["status"] in {"approved", "pushed"}]
    if not ready:
        raise HTTPException(409, "No approved products to export yet.")
    return Response(
        export_products_csv(ready),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="shopcopy-export.csv"'},
    )
