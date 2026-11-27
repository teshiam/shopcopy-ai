from app.generate import (
    enforce_limits,
    extract_json,
    lint_copy,
    sanitize_html,
    truncate_words,
)
from app.models import BrandVoice, ProductCopy


def _copy(**overrides) -> ProductCopy:
    base = dict(
        description_html="<p>A fine product.</p>",
        seo_title="Fine Product | Brand",
        meta_description="A fine product for fine people.",
        bullet_points=["One", "Two", "Three"],
        alt_text="A fine product",
        tags=["Fine", "fine", " Product "],
    )
    base.update(overrides)
    return ProductCopy(**base)


def test_truncate_words_cuts_on_word_boundary():
    out = truncate_words("The quick brown fox jumps over the lazy dog", 20)
    assert out == "The quick brown fox"
    assert len(out) <= 20


def test_truncate_words_leaves_short_text_alone():
    assert truncate_words("short", 60) == "short"


def test_sanitize_html_removes_scripts_attributes_and_unknown_tags():
    dirty = (
        '<p onclick="x()">Hi <script>alert(1)</script>'
        '<a href="http://x">link</a><strong>ok</strong></p>'
    )
    assert sanitize_html(dirty) == "<p>Hi link<strong>ok</strong></p>"


def test_enforce_limits_trims_and_normalises():
    copy = enforce_limits(
        _copy(seo_title="word " * 30, meta_description="x " * 200, bullet_points=["a"] * 9)
    )
    assert len(copy.seo_title) <= 60
    assert len(copy.meta_description) <= 155
    assert len(copy.bullet_points) == 5
    assert copy.tags == ["fine", "product"]


def test_lint_flags_banned_words_whole_word_only():
    voice = BrandVoice(banned_words=["cheap"])
    flagged = lint_copy(_copy(description_html="<p>A cheap trick.</p>"), voice)
    assert any('banned word "cheap"' in w for w in flagged)
    partial = lint_copy(_copy(description_html="<p>Cheaper</p>"), voice)
    assert not any("banned" in w for w in partial)


def test_lint_flags_length_and_bullets():
    warnings = lint_copy(_copy(seo_title="x" * 80, bullet_points=["one"]), BrandVoice())
    assert any("SEO title" in w for w in warnings)
    assert any("Fewer than 3" in w for w in warnings)


def test_extract_json_handles_fences_and_chatter():
    reply = 'Sure! Here you go:\n```json\n{"a": 1}\n```\nHope that helps.'
    assert extract_json(reply) == '{"a": 1}'
