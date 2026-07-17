"""Planner service — decides today's research focus.

Purpose:
    Uses Amazon Bedrock (Nova Micro) to select a specific research sub-topic
    for today, informed by the user's interests and the agent's own memory of
    recent runs, so briefings rotate instead of repeating.

Inputs:
    User interests, recent :class:`models.RunRecord` history, current date.

Outputs:
    A validated :class:`models.ResearchPlan`.

Exceptions:
    Falls back to a deterministic plan (round-robin over interests) if the
    model output cannot be parsed after retries — the agent must never skip
    a morning because of one bad LLM response.
"""

from __future__ import annotations

from datetime import date

from pydantic import ValidationError

import prompts
from bedrock_client import BedrockClient
from models import ResearchPlan, RunRecord
from utils import get_logger

logger = get_logger(__name__)


class Planner:
    """Chooses the daily research focus via Bedrock, with a safe fallback."""

    def __init__(self, bedrock: BedrockClient, user_interests: list[str]) -> None:
        """
        Args:
            bedrock: Shared Bedrock JSON client.
            user_interests: Long-term interests from configuration.
        """
        self._bedrock = bedrock
        self._interests = user_interests

    def plan(self, history: list[RunRecord], today: date) -> ResearchPlan:
        """Produce today's research plan.

        Args:
            history: Recent run records, most recent first.
            today: Current date (injected for testability).

        Returns:
            A :class:`ResearchPlan`; from the LLM when possible, otherwise a
            deterministic fallback.
        """
        logger.info("Planning today's research focus…")
        try:
            payload = self._bedrock.invoke_json(
                prompts.PLANNER_SYSTEM,
                prompts.PLANNER_USER.format(
                    current_date=today.isoformat(),
                    interests="\n".join(f"- {i}" for i in self._interests),
                    history=self._format_history(history),
                ),
            )
            plan = ResearchPlan.model_validate(payload)
            if not plan.topic.strip() or not plan.keywords:
                raise ValueError("Planner returned an empty topic or keyword list.")
            logger.info("Planner chose topic: '%s' (keywords=%s)", plan.topic, plan.keywords)
            return plan
        except (ValueError, ValidationError, RuntimeError) as exc:
            logger.warning("Planner LLM failed (%s); using deterministic fallback.", exc)
            return self._fallback_plan(history, today)

    def _format_history(self, history: list[RunRecord]) -> str:
        """Render run history for the prompt (or an explicit first-run note)."""
        if not history:
            return "(no previous runs — this is the agent's first briefing)"
        lines = []
        for record in history:
            lines.append(
                f"- {record.run_date}: topic '{record.topic}', "
                f"recommended {len(record.recommended_paper_ids)} papers"
                + (f", suggested next: '{record.next_topic_suggestion}'"
                   if record.next_topic_suggestion else "")
            )
        return "\n".join(lines)

    def _fallback_plan(self, history: list[RunRecord], today: date) -> ResearchPlan:
        """Deterministic rotation over interests keyed by ordinal date.

        Guarantees the pipeline continues even if Bedrock is unavailable.
        """
        recent_topics = {record.topic.lower() for record in history}
        candidates = [i for i in self._interests if i.lower() not in recent_topics]
        pool = candidates or self._interests
        topic = pool[today.toordinal() % len(pool)]
        return ResearchPlan(
            topic=topic,
            keywords=[topic],
            avoid_topics=sorted(recent_topics),
            rationale="Fallback plan: deterministic rotation over configured interests.",
        )
