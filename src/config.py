"""Application configuration for ResearchPilot AI.

Purpose:
    Load and validate every runtime setting from environment variables.
    No other module reads ``os.environ`` directly.

Inputs:
    Environment variables (set by the SAM template in production, or a
    local ``.env``-style export during development).

Outputs:
    An immutable, validated :class:`AppConfig` instance.

Exceptions:
    ``ValueError`` if a required variable is missing or malformed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _require(name: str) -> str:
    """Return a required environment variable or raise a clear error."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Required environment variable '{name}' is not set.")
    return value


def _csv(name: str, default: str = "") -> list[str]:
    """Parse a comma-separated environment variable into a clean list."""
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class AppConfig:
    """Immutable runtime configuration.

    Attributes mirror the environment variables documented in template.yaml.
    """

    # Identity / delivery
    sender_email: str
    recipient_email: str

    # AWS resources
    table_name: str
    bedrock_model_id: str
    aws_region: str

    # Agent behaviour
    user_interests: list[str] = field(default_factory=list)
    max_papers_in_digest: int = 5
    max_results_per_source: int = 25
    recency_window_days: int = 14
    history_lookback_runs: int = 7

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Build the configuration from environment variables.

        Returns:
            A fully validated :class:`AppConfig`.

        Raises:
            ValueError: when a required variable is missing or non-numeric
                values are supplied for numeric settings.
        """
        interests = _csv("USER_INTERESTS")
        if not interests:
            raise ValueError("USER_INTERESTS must contain at least one interest.")

        return cls(
            sender_email=_require("SENDER_EMAIL"),
            recipient_email=_require("RECIPIENT_EMAIL"),
            table_name=_require("TABLE_NAME"),
            bedrock_model_id=os.environ.get("BEDROCK_MODEL_ID", "amazon.nova-micro-v1:0"),
            aws_region=os.environ.get("AWS_REGION", "us-east-1"),
            user_interests=interests,
            max_papers_in_digest=int(os.environ.get("MAX_PAPERS_IN_DIGEST", "5")),
            max_results_per_source=int(os.environ.get("MAX_RESULTS_PER_SOURCE", "25")),
            recency_window_days=int(os.environ.get("RECENCY_WINDOW_DAYS", "14")),
            history_lookback_runs=int(os.environ.get("HISTORY_LOOKBACK_RUNS", "7")),
        )
