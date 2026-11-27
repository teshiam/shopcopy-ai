import json

import pytest

from app.generate import GenerationError, build_prompts, generate_copy, generate_template
from app.models import BrandVoice

PRODUCT = {
    "title": "Lowen Linen Dress",
    "vendor": "Linen Atelier",
    "product_type": "Dress",
    "tags": ["summer"],
    "body_html": "<p>A relaxed dress.</p>",
    "attributes": {"material": "Linen", "color": "Sand", "features": "Side pockets; Relaxed fit"},
}

VALID = {
    "description_html": "<p>Light and breezy.</p>",
    "seo_title": "Lowen Linen Dress | Linen Atelier",
    "meta_description": "A relaxed linen dress with pockets.",
    "bullet_points": ["Side pockets", "Relaxed fit", "Pure linen"],
    "alt_text": "Sand linen dress",
    "tags": ["summer", "linen"],
}


def test_template_uses_only_provided_facts():
    copy = generate_template(PRODUCT, BrandVoice())
    assert "Lowen Linen Dress" in copy.description_html
    assert "linen" in copy.description_html.lower()
    assert copy.alt_text == "Lowen Linen Dress in sand"
    assert "summer" in copy.tags and "dress" in copy.tags
    assert "Side pockets" in copy.bullet_points
    assert "Key features include side pockets and relaxed fit." in copy.description_html


def test_template_does_not_turn_long_materials_into_tags():
    product = {**PRODUCT, "attributes": {"material": "Velvet upholstery over a solid pine frame"}}
    copy = generate_template(product, BrandVoice())
    assert not any("velvet" in t for t in copy.tags)


def test_prompt_contains_voice_and_facts():
    voice = BrandVoice(tone="Playful", banned_words=["cheap"])
    system, user = build_prompts(PRODUCT, voice)
    assert "Playful" in system and "cheap" in system
    assert "Lowen Linen Dress" in user and "Sand" in user


def test_llm_reply_with_fences_is_parsed_and_trimmed():
    reply = "```json\n" + json.dumps({**VALID, "seo_title": "x " * 50}) + "\n```"
    copy = generate_copy(PRODUCT, BrandVoice(), complete=lambda s, u: reply)
    assert len(copy.seo_title) <= 60
    assert copy.tags == ["summer", "linen"]


def test_invalid_reply_is_retried_with_error_feedback():
    prompts = []

    def complete(system, user):
        prompts.append(user)
        return "not json at all" if len(prompts) == 1 else json.dumps(VALID)

    copy = generate_copy(PRODUCT, BrandVoice(), complete=complete)
    assert copy.seo_title.startswith("Lowen")
    assert len(prompts) == 2 and "previous reply was invalid" in prompts[1]


def test_gives_up_after_second_invalid_reply():
    with pytest.raises(GenerationError):
        generate_copy(PRODUCT, BrandVoice(), complete=lambda s, u: '{"seo_title": 1}')


def test_openai_compatible_provider_path(monkeypatch):
    import openai

    from app.config import settings

    class FakeCompletions:
        def create(self, **kwargs):
            message = type("M", (), {"content": json.dumps(VALID)})()
            return type("R", (), {"choices": [type("C", (), {"message": message})()]})()

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = type("Chat", (), {"completions": FakeCompletions()})()

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setattr(settings, "llm_provider", "openai_compatible")
    assert generate_copy(PRODUCT, BrandVoice()).seo_title.startswith("Lowen")
