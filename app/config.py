from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_path: str = "shopcopy.db"
    cors_origins: str = "http://localhost:3000"

    # How copy is produced:
    #   template           - no LLM: copy built from product attributes (free, offline)
    #   openai_compatible  - any OpenAI-style endpoint (Groq, Gemini, OpenRouter, Ollama, ...)
    #   anthropic          - Claude via the Anthropic API
    llm_provider: Literal["template", "openai_compatible", "anthropic"] = "template"
    llm_model: str = ""
    llm_base_url: str = ""
    llm_api_key: str = ""
    anthropic_api_key: str = ""

    # Optional Shopify connection (a free development store works)
    shopify_store: str = ""  # e.g. my-store.myshopify.com
    shopify_access_token: str = ""
    shopify_api_version: str = "2026-10"

    generation_concurrency: int = 2  # keep low so free LLM tiers don't rate-limit you


settings = Settings()
