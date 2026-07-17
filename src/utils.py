"""Shared utilities for ResearchPilot AI.

Purpose:
    Cross-cutting helpers: structured logging setup, retry with exponential
    backoff for transient failures, and robust JSON extraction from LLM text.

Inputs/Outputs:
    Pure helpers with no AWS dependencies.
"""

from __future__ import annotations

import functools
import json
import logging
import random
import re
import time
from typing import Any, Callable, TypeVar

T = TypeVar("T")

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def get_logger(name: str) -> logging.Logger:
    """Return a module logger configured for CloudWatch-friendly output.

    Args:
        name: Usually ``__name__`` of the calling module.

    Returns:
        A configured :class:`logging.Logger` (INFO level by default).
    """
    logger = logging.getLogger(name)
    if not logging.getLogger().handlers:  # local runs; Lambda pre-configures root
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s — %(message)s")
        )
        logging.getLogger().addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


def retry(
    *,
    attempts: int = 3,
    base_delay_seconds: float = 1.0,
    retriable: tuple[type[Exception], ...] = (Exception,),
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator: retry transient failures with exponential backoff + jitter.

    Args:
        attempts: Total attempts including the first call.
        base_delay_seconds: Delay before the second attempt; doubles each retry.
        retriable: Exception types that trigger a retry.

    Returns:
        The decorated callable.

    Raises:
        The last exception if every attempt fails.
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            logger = logging.getLogger(func.__module__)
            for attempt in range(1, attempts + 1):
                try:
                    return func(*args, **kwargs)
                except retriable as exc:
                    if attempt == attempts:
                        logger.error(
                            "%s failed after %d attempts: %s", func.__name__, attempts, exc
                        )
                        raise
                    delay = base_delay_seconds * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
                    logger.warning(
                        "%s attempt %d/%d failed (%s); retrying in %.1fs",
                        func.__name__, attempt, attempts, exc, delay,
                    )
                    time.sleep(delay)
            raise RuntimeError("unreachable")  # pragma: no cover

        return wrapper

    return decorator


def extract_json(text: str) -> dict[str, Any]:
    """Extract the first JSON object from raw LLM output.

    Handles plain JSON, markdown code fences, and leading/trailing prose.

    Args:
        text: Raw model output.

    Returns:
        The parsed JSON object.

    Raises:
        ValueError: if no parseable JSON object is found.
    """
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate, flags=re.DOTALL).strip()
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        match = _JSON_BLOCK.search(candidate)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Model returned malformed JSON: {exc}") from exc
    raise ValueError(f"No JSON object found in model output: {text[:200]!r}")
