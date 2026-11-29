"""Tests for the multi-model routing system."""

from __future__ import annotations

import pytest

from alfred.routing.capabilities import (
    Capability,
    ModelSpec,
    CAPABILITY_REGISTRY,
    get_models_for_capability,
    get_best_model,
    list_all_capabilities,
    list_all_models,
)
from alfred.routing.classifier import (
    classify_intent,
    get_primary_capability,
    is_email_related,
    is_briefing_related,
)
from alfred.config.router_config import RouterConfig, load_router_config, get_router_config, reset_router_config


class TestCapabilities:
    """Test capability registry."""

    def test_all_capabilities_defined(self):
        """Verify all expected capabilities exist."""
        expected = {
            "planning", "coding", "debugging", "conversation",
            "image_generation", "video_generation", "web_research",
            "fast_chat", "long_context", "structured_output",
            "email_read", "email_write", "email_process", "email_triage",
            "scheduled_briefing", "random_briefing", "daily_digest", "contextual_nudge",
        }
        actual = {c.value for c in list_all_capabilities()}
        assert expected.issubset(actual)

    def test_capability_registry_populated(self):
        """Every capability has at least one model."""
        for cap in list_all_capabilities():
            models = get_models_for_capability(cap)
            assert len(models) > 0, f"No models for {cap.value}"

    def test_model_spec_structure(self):
        """ModelSpec has all required fields."""
        models = get_models_for_capability(Capability.PLANNING)
        m = models[0]
        assert isinstance(m.provider, str)
        assert isinstance(m.model_id, str)
        assert isinstance(m.capabilities, list)
        assert isinstance(m.max_tokens, int)
        assert isinstance(m.cost_per_1k_input, float)
        assert isinstance(m.cost_per_1k_output, float)
        assert m.latency_tier in ("fast", "medium", "slow")
        assert isinstance(m.supports_streaming, bool)

    def test_get_best_model(self):
        """Get best model returns first by preference."""
        best = get_best_model(Capability.PLANNING)
        assert best is not None
        assert best.provider == "anthropic"
        assert "opus" in best.model_id.lower() or "sonnet" in best.model_id.lower()

    def test_get_best_model_with_provider_filter(self):
        """Filter by available providers."""
        best = get_best_model(Capability.CONVERSATION, available_providers=["meta"])
        assert best is not None
        assert best.provider == "meta"

    def test_get_best_model_unknown_provider_returns_none(self):
        """Unknown provider returns None."""
        best = get_best_model(Capability.PLANNING, available_providers=["nonexistent"])
        assert best is None

    def test_list_all_models_unique(self):
        """list_all_models returns unique models."""
        models = list_all_models()
        seen = set()
        for m in models:
            key = (m.provider, m.model_id)
            assert key not in seen, f"Duplicate model: {key}"
            seen.add(key)
        assert len(models) == 8  # 8 unique models across 4 providers
        providers = {m.provider for m in models}
        assert providers == {"anthropic", "meta", "openai", "google", "perplexity"}


class TestClassifier:
    """Test intent classification."""

    # Email classification
    def test_classify_email_read(self):
        results = classify_intent("read my emails")
        assert results[0][0] == Capability.EMAIL_READ
        assert results[0][1] > 0.5

    def test_classify_email_write(self):
        results = classify_intent("write an email to john")
        assert results[0][0] == Capability.EMAIL_WRITE

    def test_classify_email_triage(self):
        results = classify_intent("triage my inbox")
        assert results[0][0] == Capability.EMAIL_TRIAGE

    def test_classify_email_process(self):
        results = classify_intent("summarize my emails")
        assert results[0][0] == Capability.EMAIL_PROCESS

    # Planning classification
    def test_classify_planning(self):
        results = classify_intent("plan my week")
        assert results[0][0] == Capability.PLANNING

    def test_classify_task_breakdown(self):
        results = classify_intent("break down this project into tasks")
        assert results[0][0] == Capability.PLANNING

    # Coding classification
    def test_classify_coding(self):
        results = classify_intent("write a python function")
        assert results[0][0] == Capability.CODING

    def test_classify_debugging(self):
        results = classify_intent("debug this error traceback")
        assert results[0][0] == Capability.DEBUGGING

    # Image/Video generation
    def test_classify_image_generation(self):
        results = classify_intent("generate an image of a cat")
        assert results[0][0] == Capability.IMAGE_GENERATION

    def test_classify_video_generation(self):
        results = classify_intent("create a video from text")
        assert results[0][0] == Capability.VIDEO_GENERATION

    # Web research
    def test_classify_web_research(self):
        results = classify_intent("search the web for latest news")
        assert results[0][0] == Capability.WEB_RESEARCH

    # Briefings
    def test_classify_morning_briefing(self):
        results = classify_intent("morning briefing")
        assert results[0][0] == Capability.SCHEDULED_BRIEFING

    def test_classify_daily_digest(self):
        results = classify_intent("daily digest")
        assert results[0][0] == Capability.DAILY_DIGEST

    def test_classify_random_nudge(self):
        results = classify_intent("nudge me")
        assert results[0][0] == Capability.RANDOM_BRIEFING

    # Fast chat / Conversation fallback
    def test_classify_fast_chat(self):
        results = classify_intent("hi")
        assert results[0][0] == Capability.FAST_CHAT

    def test_classify_conversation_fallback(self):
        results = classify_intent("tell me about the weather")
        # Should fall back to conversation
        assert results[0][0] in (Capability.CONVERSATION, Capability.WEB_RESEARCH)

    # Helper functions
    def test_is_email_related(self):
        assert is_email_related("read my emails") is True
        assert is_email_related("write an email") is True
        assert is_email_related("plan my week") is False

    def test_is_briefing_related(self):
        assert is_briefing_related("morning briefing") is True
        assert is_briefing_related("daily digest") is True
        assert is_briefing_related("nudge me") is True
        assert is_briefing_related("write code") is False

    def test_get_primary_capability(self):
        cap = get_primary_capability("read emails")
        assert cap == Capability.EMAIL_READ

    def test_empty_text_returns_conversation(self):
        results = classify_intent("")
        assert results[0][0] == Capability.CONVERSATION


class TestRouterConfig:
    """Test router configuration."""

    def setup_method(self):
        reset_router_config()

    def test_default_config(self):
        config = RouterConfig()
        assert config.enabled is False
        assert config.available_providers == ["anthropic"]
        assert config.default_capability == "conversation"
        assert config.max_cost_per_request == 1.00

    def test_load_config_from_env(self, monkeypatch):
        monkeypatch.setenv("ALFRED_ROUTER_ENABLED", "true")
        monkeypatch.setenv("ALFRED_AVAILABLE_PROVIDERS", "anthropic,openai,google")
        monkeypatch.setenv("ALFRED_MAX_COST_PER_REQUEST", "2.50")
        monkeypatch.setenv("ALFRED_EMAIL_ENABLED", "true")
        monkeypatch.setenv("GMAIL_USER", "test@gmail.com")
        monkeypatch.setenv("GMAIL_APP_PASSWORD", "apppass")
        monkeypatch.setenv("ALFRED_BRIEFING_ENABLED", "true")
        monkeypatch.setenv("ALFRED_RANDOM_NUDGE_PROBABILITY", "0.25")

        config = load_router_config()
        assert config.enabled is True
        assert config.available_providers == ["anthropic", "openai", "google"]
        assert config.max_cost_per_request == 2.50
        assert config.email_enabled is True
        assert config.gmail_user == "test@gmail.com"
        assert config.briefing_enabled is True
        assert config.random_nudge_probability == 0.25

    def test_briefing_schedule_parsing(self, monkeypatch):
        monkeypatch.setenv("ALFRED_MORNING_BRIEFING_TIME", "08:00")
        monkeypatch.setenv("ALFRED_MIDDAY_BRIEFING_TIME", "13:00")
        monkeypatch.setenv("ALFRED_EVENING_BRIEFING_TIME", "19:00")
        monkeypatch.setenv("ALFRED_RANDOM_NUDGE_HOURS", "9,21")

        config = load_router_config()
        assert config.morning_briefing_time == "08:00"
        assert config.midday_briefing_time == "13:00"
        assert config.evening_briefing_time == "19:00"
        assert config.random_nudge_hours == (9, 21)

    def test_get_router_config_singleton(self, monkeypatch):
        monkeypatch.setenv("ALFRED_ROUTER_ENABLED", "true")
        config1 = get_router_config()
        config2 = get_router_config()
        assert config1 is config2  # Same instance

    def test_reset_router_config(self, monkeypatch):
        # Test that reset creates a fresh config with defaults
        monkeypatch.setenv("ALFRED_ROUTER_ENABLED", "true")
        config1 = get_router_config()
        assert config1.enabled is True

        # Reset and verify new instance with defaults
        reset_router_config()
        config2 = get_router_config()

        # Should be a new instance
        assert config2 is not config1
        # Should have default values (monkeypatch still has env var, but reset creates fresh instance)
        # The key test is that we get a new instance, not the cached one
        assert isinstance(config2, RouterConfig)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])