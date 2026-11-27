"""Copy generation: providers, structured-output parsing, and guardrails.

The LLM is never trusted. Whatever it returns is parsed into a strict schema, trimmed to SEO
limits, stripped of unsafe HTML, and linted against the brand voice before a human sees it.
"""

import html
import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from pydantic import ValidationError

from . import repo
from .config import settings
from .models import BrandVoice, ProductCopy

LIMITS = {"seo_title": 60, "meta_description": 155, "alt_text": 125}
ALLOWED_HTML = {"p", "ul", "ol", "li", "strong", "em", "br", "h3"}


class GenerationError(RuntimeError):
    pass


# ---------------------------------------------------------------- guardrails
def strip_html(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", text or "")).replace("\xa0", " ").strip()


def sanitize_html(raw: str) -> str:
    """Keep a small whitelist of tags and drop all attributes, scripts and styles."""
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", raw)
    raw = re.sub(r"(?s)<!--.*?-->", "", raw)

    def keep(match: re.Match[str]) -> str:
        closing, name = match.group(1), match.group(2).lower()
        if name not in ALLOWED_HTML:
            return ""
        return "<br>" if name == "br" else f"<{closing}{name}>"

    return re.sub(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>", keep, raw).strip()


def truncate_words(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;:-–|")


def _clean_tags(tags: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for tag in tags:
        t = " ".join(str(tag).lower().split())
        if t:
            seen.setdefault(t, None)
    return list(seen)[:10]


def enforce_limits(copy: ProductCopy) -> ProductCopy:
    return ProductCopy(
        description_html=sanitize_html(copy.description_html),
        seo_title=truncate_words(copy.seo_title, LIMITS["seo_title"]),
        meta_description=truncate_words(copy.meta_description, LIMITS["meta_description"]),
        bullet_points=[" ".join(b.split()) for b in copy.bullet_points if b.strip()][:5],
        alt_text=truncate_words(copy.alt_text, LIMITS["alt_text"]),
        tags=_clean_tags(copy.tags),
    )


def lint_copy(copy: ProductCopy, voice: BrandVoice) -> list[str]:
    """Human-readable warnings shown next to the copy in the review UI."""
    warnings: list[str] = []
    if len(copy.seo_title) > LIMITS["seo_title"]:
        warnings.append(f"SEO title is {len(copy.seo_title)} chars (max {LIMITS['seo_title']}).")
    if len(copy.meta_description) > LIMITS["meta_description"]:
        n = len(copy.meta_description)
        warnings.append(f"Meta description is {n} chars (max {LIMITS['meta_description']}).")
    if len(copy.alt_text) > LIMITS["alt_text"]:
        warnings.append(f"Alt text is {len(copy.alt_text)} chars (max {LIMITS['alt_text']}).")
    if not copy.description_html.strip():
        warnings.append("Description is empty.")
    if len(copy.bullet_points) < 3:
        warnings.append("Fewer than 3 bullet points.")

    haystack = " ".join(
        [strip_html(copy.description_html), copy.seo_title, copy.meta_description,
         copy.alt_text, *copy.bullet_points]
    ).lower()  # fmt: skip
    for word in voice.banned_words:
        w = word.strip().lower()
        if w and re.search(rf"(?<!\w){re.escape(w)}(?!\w)", haystack):
            warnings.append(f'Contains banned word "{w}".')
    return warnings


# ---------------------------------------------------------------- free template mode
def _sentence(text: str) -> str:
    text = text.strip().rstrip(".")
    return f"{text}." if text else ""


def generate_template(product: dict[str, Any], voice: BrandVoice) -> ProductCopy:
    """Deterministic copy from product facts. No LLM, no network, no cost.

    It does not use the brand voice tone (only an LLM can); banned words are still linted.
    """
    title = product["title"]
    vendor = product.get("vendor", "")
    ptype = (product.get("product_type") or "product").lower()
    attrs = {k: v for k, v in (product.get("attributes") or {}).items() if v}
    material, color = attrs.get("material"), attrs.get("color")
    features = [f.strip() for f in attrs.get("features", "").split(";") if f.strip()]

    first = f"The {title} is a {ptype}"
    if vendor:
        first += f" from {vendor}"
    if material:
        first += f", made from {material.lower()}"
    sentences = [_sentence(first)]
    if features:
        highlights = " and ".join(f.lower() for f in features[:2])
        sentences.append(_sentence(f"Key features include {highlights}"))
    existing = strip_html(product.get("body_html", ""))
    if existing:
        sentences.append(_sentence(truncate_words(existing, 200)))
    sentences = [s for s in sentences if s]

    facts = [(k.replace("_", " ").capitalize(), v) for k, v in attrs.items() if k != "features"]
    bullets = [f"{label}: {value}" for label, value in facts]
    bullets = (features + bullets)[:5]

    seo_title = f"{title} | {vendor}" if vendor else title
    meta = " ".join(sentences[:2]) or f"Shop the {title}."
    alt = f"{title} in {color.lower()}" if color else title
    # Long material descriptions make poor tags, so only short values are promoted.
    short = [t.lower() for t in (material, color) if t and len(t.split()) <= 3]
    tags = [*product.get("tags", []), ptype, *short]

    return ProductCopy(
        description_html="<p>" + " ".join(sentences) + "</p>",
        seo_title=seo_title,
        meta_description=meta,
        bullet_points=bullets,
        alt_text=alt,
        tags=tags,
    )


# ---------------------------------------------------------------- LLM mode
SYSTEM_PROMPT = """You are an e-commerce copywriter and SEO specialist. Write product copy \
using ONLY the facts provided. Never invent materials, dimensions, certifications, or claims.

Brand voice:
- Tone: {tone}
- Audience: {audience}
- Never use these words: {banned}
- Extra notes: {notes}

Reply with ONLY a JSON object, no prose and no code fences, with exactly these keys:
{{
  "description_html": "2 short paragraphs of HTML using only <p>, <strong>, <em>",
  "seo_title": "max 60 characters, include the product name",
  "meta_description": "max 155 characters, specific, includes a reason to click",
  "bullet_points": ["3 to 5 short benefit-led bullets, plain text"],
  "alt_text": "max 125 characters, describes the product image plainly",
  "tags": ["up to 8 lowercase tags; keep every existing tag"]
}}"""


def build_prompts(product: dict[str, Any], voice: BrandVoice) -> tuple[str, str]:
    system = SYSTEM_PROMPT.format(
        tone=voice.tone or "neutral",
        audience=voice.audience or "general shoppers",
        banned=", ".join(voice.banned_words) or "none",
        notes=voice.notes or "none",
    )
    facts = {
        "title": product["title"],
        "vendor": product.get("vendor", ""),
        "product_type": product.get("product_type", ""),
        "existing_tags": product.get("tags", []),
        "existing_description": strip_html(product.get("body_html", "")),
        "attributes": product.get("attributes", {}),
    }
    return system, "Product facts:\n" + json.dumps(facts, indent=2)


def extract_json(text: str) -> str:
    """Pull the JSON object out of a reply that may include code fences or chatter."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("No JSON object found in the model reply.")
    return text[start : end + 1]


Completer = Callable[[str, str], str]


def _openai_completer() -> Completer:
    from openai import OpenAI

    client = OpenAI(
        base_url=settings.llm_base_url or None,
        api_key=settings.llm_api_key or "not-needed",  # local servers like Ollama ignore it
    )

    def complete(system: str, user: str) -> str:
        res = client.chat.completions.create(
            model=settings.llm_model,
            max_tokens=1200,
            temperature=0.4,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        return res.choices[0].message.content or ""

    return complete


def _anthropic_completer() -> Completer:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key or None)

    def complete(system: str, user: str) -> str:
        res = client.messages.create(
            model=settings.llm_model or "claude-sonnet-5-5",
            max_tokens=1200,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(b.text for b in res.content if b.type == "text")

    return complete


def generate_copy(
    product: dict[str, Any], voice: BrandVoice, complete: Completer | None = None
) -> ProductCopy:
    if complete is None:
        if settings.llm_provider == "template":
            return enforce_limits(generate_template(product, voice))
        complete = (
            _openai_completer() if settings.llm_provider == "openai_compatible"
            else _anthropic_completer()
        )  # fmt: skip

    system, user = build_prompts(product, voice)
    last_error = ""
    for attempt in range(2):  # one retry with the validation error fed back to the model
        prompt = user if attempt == 0 else (
            f"{user}\n\nYour previous reply was invalid ({last_error}). "
            "Reply with ONLY the JSON object."
        )  # fmt: skip
        reply = complete(system, prompt)
        try:
            return enforce_limits(ProductCopy.model_validate_json(extract_json(reply)))
        except (ValueError, ValidationError) as exc:
            last_error = str(exc).splitlines()[0][:160]
    raise GenerationError(f"The model did not return valid copy: {last_error}")


# ---------------------------------------------------------------- jobs
def generate_for_product(product_id: int) -> None:
    product = repo.get_product(product_id)
    if product is None:
        return
    voice = repo.get_voice()
    try:
        copy = generate_copy(product, voice)
        repo.update_product(
            product_id,
            status="generated",
            generated=copy.model_dump(),
            warnings=lint_copy(copy, voice),
            error=None,
        )
    except Exception as exc:  # recorded on the product so the UI can show it
        repo.update_product(product_id, status="error", error=str(exc)[:300])


def generate_many(product_ids: list[int]) -> None:
    with ThreadPoolExecutor(max_workers=max(1, settings.generation_concurrency)) as pool:
        list(pool.map(generate_for_product, product_ids))
