# ShopCopy AI

**Generate, review, and publish on-brand product descriptions and SEO copy for Shopify stores.**

ShopCopy AI takes a catalogue of products (a CSV, or straight from your Shopify store), writes product
descriptions, SEO titles, meta descriptions, bullet points, image alt text, and tags in your brand
voice, then puts a human in the loop: review every word, edit it, approve it, and export a
Shopify-ready CSV or push the approved copy to your store.

> 🎥 **Demo:** _add a GIF or screenshot here_ · 🌐 **Live:** _add your deployed URL here_

## Why it's built this way

AI copy at catalogue scale fails in predictable ways: invented product facts, off-brand wording,
truncated SEO fields, and unsafe HTML. ShopCopy AI treats the model as an untrusted component:

- **Facts only:** the prompt contains the product's real attributes and instructs the model not to invent anything
- **Strict structured output:** replies are parsed into a typed schema (Pydantic). Invalid JSON is retried once with the validation error fed back to the model
- **Guardrails after generation:** SEO fields are trimmed to search limits on word boundaries, HTML is reduced to a safe tag whitelist, and tags are normalised
- **Brand-voice linting:** banned words and length problems show up as warnings next to the copy, in every mode
- **Human approval gate:** nothing can be exported or pushed until a person approves it, and editing approved copy revokes the approval
- **Safe Shopify writes:** descriptions and SEO fields are updated with `productUpdate`, and tags are added with `tagsAdd` so existing tags are never overwritten

## Features

- Import products from **CSV** or your **Shopify** store (Admin GraphQL API)
- **Bulk generation** in a background job with live status and configurable concurrency
- Side-by-side **current vs generated** view with character counters and a live **Google-style SERP preview**
- **Brand voice** profile: tone, audience, banned words, notes
- **Export CSV** in Shopify's product-import format, or **push to Shopify**
- **Free to run:** a template mode needs no LLM, and free LLM tiers or a local model plug in via one setting

## Architecture

```mermaid
flowchart LR
    CSV[CSV upload] --> API
    SHOP[(Shopify Admin API)] <-->|import / push| API
    UI[Next.js review UI] <--> API[FastAPI]
    API --> DB[(SQLite)]
    API --> JOB[Background generation job]
    JOB --> GEN{Provider}
    GEN -->|template| T[Attribute-based copy]
    GEN -->|openai-compatible / anthropic| LLM[LLM]
    T --> G[Guardrails: parse, trim, sanitise, lint]
    LLM --> G
    G --> DB
```

## Quick start (100% free, no API keys)

Requires Python 3.11+ and Node 20+.

```bash
git clone https://github.com/<you>/shopcopy-ai && cd shopcopy-ai
cp .env.example .env                       # defaults to free "template" mode
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload              # API on http://localhost:8000 (docs at /docs)
```

In a second terminal:

```bash
cd web && cp .env.example .env.local && npm install && npm run dev   # UI on http://localhost:3000
```

Or run the API with Docker: `docker compose up --build`.

Open http://localhost:3000, click **Load sample products**, then **Generate**.

## Copy modes

| Mode | Cost | What you get |
|---|---|---|
| `template` (default) | Free, offline | Copy built from the product's attributes. Accurate and consistent, but plain. Ignores tone. |
| `openai_compatible` | Free tiers or local | Fluent, on-brand copy from Groq, Gemini, OpenRouter, Ollama, or any OpenAI-style endpoint |
| `anthropic` | Paid | Fluent, on-brand copy from Claude |

For free LLM output, uncomment one block in `.env` (all are in `.env.example`). Free-tier limits and
model names change often, so check each provider's page. Keep `GENERATION_CONCURRENCY` low to avoid rate limits.

## Connecting Shopify (optional)

1. Create a free **development store** from a Shopify Partners account, or use a store you manage.
2. In the store admin, create a **custom app** with the `read_products` and `write_products` scopes and copy its Admin API access token.
3. Set `SHOPIFY_STORE` and `SHOPIFY_ACCESS_TOKEN` in `.env` and restart the API.
4. Use **Import from Shopify**, generate, approve, then **Push to Shopify**.

Try it on a development store first. Image alt text is included in the CSV export but is not pushed
by the API, because Shopify stores alt text on media rather than on the product.

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Active copy mode and whether Shopify is configured |
| `GET` / `PUT` | `/brand-voice` | Read or update the brand voice |
| `GET` | `/products` | List products with copy, status and warnings |
| `POST` | `/products/import-csv` | Import products from a CSV (needs a `title` column) |
| `POST` | `/products/sample` | Load the sample catalogue |
| `POST` | `/products/import-shopify` | Import products from the connected store |
| `POST` | `/products/generate` | Queue generation (`{"ids": [..]}` or all pending) |
| `PUT` | `/products/{id}/copy` | Save edited copy (revokes approval) |
| `POST` | `/products/{id}/status` | Approve or revoke approval |
| `POST` | `/products/{id}/push` | Push approved copy to Shopify |
| `GET` | `/export.csv` | Approved copy in Shopify's import format |

## Design decisions and trade-offs

- **SQLite:** zero setup keeps the project free and instant to run. The repository layer is the only
  place that touches SQL, so moving to Postgres is a contained change.
- **Background task with polling:** generation runs in a FastAPI background task and the UI polls
  product status. A queue such as Celery or RQ is the next step for multi-user scale.
- **Template mode as a first-class provider:** the whole workflow is testable offline, and it
  doubles as a fallback when a free LLM tier rate-limits.
- **`tagsAdd` over `tags` in `productUpdate`:** updating tags overwrites existing ones, which is a
  dangerous default on a live store.
- **Approval gate on every write path:** both the CSV export and the Shopify push require approved copy.

## Roadmap

- [ ] Multi-language generation
- [ ] Per-collection brand voices and A/B copy variants
- [ ] Alt-text push via Shopify media updates
- [ ] Postgres and a job queue for multi-user deployment
- [ ] Shopify OAuth install flow instead of a pasted token

## Project layout

```
app/
  main.py        FastAPI routes
  generate.py    providers, structured-output parsing, guardrails, jobs
  shopify.py     Admin GraphQL client
  csvio.py       CSV import and Shopify-format export
  repo.py, db.py SQLite persistence
  models.py      Pydantic schemas
web/             Next.js (App Router, TypeScript) review UI
tests/           pytest suite (guardrails, generation, CSV, Shopify client, API flow)
```

## License

MIT
