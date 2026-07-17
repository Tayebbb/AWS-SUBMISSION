"""Thin Amazon Bedrock client wrapper.

Purpose:
    One cohesive place for the Bedrock ``converse`` call, JSON-mode prompting,
    retries and token accounting — shared by the Planner and the Reasoner so
    neither duplicates transport concerns.

Inputs:
    A ``boto3`` ``bedrock-runtime`` client, a model id, and prompt strings.

Outputs:
    Parsed JSON dictionaries from model responses.

Exceptions:
    ``RuntimeError`` on empty responses; ``ValueError`` on malformed JSON
    (after retries are exhausted).
"""

from __future__ import annotations

from typing import Any

from botocore.exceptions import ClientError

from utils import extract_json, get_logger, retry

logger = get_logger(__name__)


class BedrockClient:
    """Invokes an Amazon Bedrock model and returns structured JSON."""

    def __init__(
        self,
        runtime_client: Any,
        model_id: str,
        *,
        max_tokens: int = 2000,
        temperature: float = 0.4,
    ) -> None:
        """
        Args:
            runtime_client: A ``boto3.client("bedrock-runtime")`` instance.
            model_id: Bedrock model id, e.g. ``amazon.nova-micro-v1:0``.
            max_tokens: Generation cap per request.
            temperature: Sampling temperature (kept low for JSON reliability).
        """
        self._client = runtime_client
        self._model_id = model_id
        self._max_tokens = max_tokens
        self._temperature = temperature

    @retry(attempts=3, base_delay_seconds=1.5, retriable=(ClientError, ValueError, RuntimeError))
    def invoke_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Send a prompt pair and parse the response as a JSON object.

        Args:
            system_prompt: Role/behaviour instructions.
            user_prompt: Task input.

        Returns:
            The parsed JSON object produced by the model.

        Raises:
            RuntimeError: if the model returns no text.
            ValueError: if the text contains no valid JSON object.
            botocore.exceptions.ClientError: on unrecoverable AWS errors.
        """
        response = self._client.converse(
            modelId=self._model_id,
            system=[{"text": system_prompt}],
            messages=[{"role": "user", "content": [{"text": user_prompt}]}],
            inferenceConfig={
                "maxTokens": self._max_tokens,
                "temperature": self._temperature,
            },
        )
        usage = response.get("usage", {})
        logger.info(
            "Bedrock call complete (model=%s, input_tokens=%s, output_tokens=%s)",
            self._model_id, usage.get("inputTokens"), usage.get("outputTokens"),
        )

        blocks = response.get("output", {}).get("message", {}).get("content", [])
        text = "".join(block.get("text", "") for block in blocks).strip()
        if not text:
            raise RuntimeError("Bedrock returned an empty response.")
        return extract_json(text)
