"""Router configuration: feature flags and provider availability."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from alfred.config.env import load_env


@dataclass
class RouterConfig:
    """Configuration for the model router."""

    # Feature flag: enable multi-model routing (default: False for safe rollout)
    enabled: bool = False

    # Available providers (comma-separated, e.g., "anthropic,openai,google,perplexity,meta")
    available_providers: List[str] = field(default_factory=lambda: ["anthropic"])

    # Default capability to use when classification is uncertain
    default_capability: str = "conversation"

    # Cost controls
    max_cost_per_request: float = 1.00  # USD
    prefer_cheaper: bool = False

    # Latency preference: "fast", "medium", "slow", or "auto"
    latency_preference: str = "auto"

    # Streaming preference
    prefer_streaming: bool = True

    # Fallback behavior
    fallback_to_default: bool = True
    default_model: str = "claude-haiku-3-5-20241022"
    default_provider: str = "anthropic"

    # Email configuration
    email_enabled: bool = False
    gmail_user: str = ""
    gmail_app_password: str = ""
    imap_server: str = "imap.gmail.com"
    imap_port: int = 993
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587

    # Briefing configuration
    briefing_enabled: bool = False
    briefing_timezone: str = "Africa/Lagos"  # UTC+1
    morning_briefing_time: str = "07:00"
    midday_briefing_time: str = "12:00"
    evening_briefing_time: str = "18:00"
    random_nudge_probability: float = 0.15  # 15% chance per hour
    random_nudge_hours: tuple = (8, 22)  # 8 AM to 10 PM
    briefing_model: str = "claude-sonnet-4-20250514"
    briefing_provider: str = "anthropic"

    # Debug
    debug: bool = False


def load_router_config() -> RouterConfig:
    """Load router configuration from environment variables."""
    load_env()  # Load .env file

    config = RouterConfig()

    # Feature flag
    config.enabled = os.getenv("ALFRED_ROUTER_ENABLED", "false").lower() == "true"

    # Available providers
    providers_str = os.getenv("ALFRED_AVAILABLE_PROVIDERS", "anthropic")
    config.available_providers = [p.strip() for p in providers_str.split(",") if p.strip()]

    # Default capability
    config.default_capability = os.getenv("ALFRED_DEFAULT_CAPABILITY", "conversation")

    # Cost controls
    config.max_cost_per_request = float(os.getenv("ALFRED_MAX_COST_PER_REQUEST", "1.00"))
    config.prefer_cheaper = os.getenv("ALFRED_PREFER_CHEAPER", "false").lower() == "true"

    # Latency preference
    config.latency_preference = os.getenv("ALFRED_LATENCY_PREFERENCE", "auto")

    # Streaming
    config.prefer_streaming = os.getenv("ALFRED_PREFER_STREAMING", "true").lower() == "true"

    # Fallback
    config.fallback_to_default = os.getenv("ALFRED_FALLBACK_TO_DEFAULT", "true").lower() == "true"
    config.default_model = os.getenv("ALFRED_DEFAULT_MODEL", "claude-haiku-3-5-20241022")
    config.default_provider = os.getenv("ALFRED_DEFAULT_PROVIDER", "anthropic")

    # Email
    config.email_enabled = os.getenv("ALFRED_EMAIL_ENABLED", "false").lower() == "true"
    config.gmail_user = os.getenv("GMAIL_USER", "")
    config.gmail_app_password = os.getenv("GMAIL_APP_PASSWORD", "")
    config.imap_server = os.getenv("GMAIL_IMAP_SERVER", "imap.gmail.com")
    config.imap_port = int(os.getenv("GMAIL_IMAP_PORT", "993"))
    config.smtp_server = os.getenv("GMAIL_SMTP_SERVER", "smtp.gmail.com")
    config.smtp_port = int(os.getenv("GMAIL_SMTP_PORT", "587"))

    # Briefing
    config.briefing_enabled = os.getenv("ALFRED_BRIEFING_ENABLED", "false").lower() == "true"
    config.briefing_timezone = os.getenv("ALFRED_BRIEFING_TIMEZONE", "Africa/Lagos")
    config.morning_briefing_time = os.getenv("ALFRED_MORNING_BRIEFING_TIME", "07:00")
    config.midday_briefing_time = os.getenv("ALFRED_MIDDAY_BRIEFING_TIME", "12:00")
    config.evening_briefing_time = os.getenv("ALFRED_EVENING_BRIEFING_TIME", "18:00")
    config.random_nudge_probability = float(os.getenv("ALFRED_RANDOM_NUDGE_PROBABILITY", "0.15"))
    hours_str = os.getenv("ALFRED_RANDOM_NUDGE_HOURS", "8,22")
    try:
        h = tuple(int(x.strip()) for x in hours_str.split(","))
        config.random_nudge_hours = h if len(h) == 2 else (8, 22)
    except ValueError:
        config.random_nudge_hours = (8, 22)
    config.briefing_model = os.getenv("ALFRED_BRIEFING_MODEL", "claude-sonnet-4-20250514")
    config.briefing_provider = os.getenv("ALFRED_BRIEFING_PROVIDER", "anthropic")

    # Debug
    config.debug = os.getenv("ALFRED_ROUTER_DEBUG", "false").lower() == "true"

    return config


# Global config instance (loaded lazily)
_config: Optional[RouterConfig] = None


def get_router_config() -> RouterConfig:
    """Get the global router config, loading it if needed."""
    global _config
    if _config is None:
        _config = load_router_config()
    return _config


def reset_router_config() -> None:
    """Reset the global config (useful for testing)."""
    global _config
    _config = None