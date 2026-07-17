"""Reasoner service (summarizer) — deep analysis of selected papers.

Purpose:
    Uses Amazon Bedrock (Nova Micro) to turn the ranked shortlist into
    structured insights: plain-English summary, why it matters, key findings,
    difficulty, audience, reading time — plus a digest-level suggestion for
    the agent's next learning topic.

Inputs:
    ``list[RankedPaper]`` and the day's :class:`ResearchPlan`.

Outputs:
    A :class:`models.Digest` ready for the Reporter.

Exceptions:
    If the model fails after retries, per-paper fallback insights are built
    from abstracts so the briefing still ships (degraded, never absent).
"""

from __future__ import annotations

from datetime import date

from pydantic import ValidationError

import prompts
from bedrock_client import BedrockClient
from models import (
    Digest,
    DigestInsights,
    PaperInsight,
    RankedPaper,
    RecommendedPaper,
    ResearchPlan,
)
from utils import get_logger

logger = get_logger(__name__)


class Reasoner:
    """Generates structured insights for ranked papers via Bedrock."""

    def __init__(self, bedrock: BedrockClient, user_interests: list[str]) -> None:
        """
        Args:
            bedrock: Shared Bedrock JSON client.
            user_interests: Used to steer audience/impact explanations.
        """
        self._bedrock = bedrock
        self._interests = user_interests

    def analyse(
        self, ranked_papers: list[RankedPaper], plan: ResearchPlan, run_date: date
    ) -> Digest:
        """Produce the full digest for today's briefing.

        Args:
            ranked_papers: Shortlist from the ranking engine (best first).
            plan: Today's research plan.
            run_date: Current date.

        Returns:
            A :class:`Digest` with the top recommendation, remaining papers
            and a next-topic suggestion.
        """
        logger.info("Generating summaries for %d papers…", len(ranked_papers))
        insights = self._reason_with_model(ranked_papers, plan)

        by_id = {insight.paper_id: insight for insight in insights.insights}
        recommended: list[RecommendedPaper] = []
        for ranked in ranked_papers:
            insight = by_id.get(ranked.paper.paper_id) or self._fallback_insight(ranked)
            recommended.append(RecommendedPaper(ranked=ranked, insight=insight))

        return Digest(
            run_date=run_date.isoformat(),
            plan=plan,
            top_recommendation=recommended[0] if recommended else None,
            other_papers=recommended[1:],
            next_topic_suggestion=insights.next_topic_suggestion,
        )

    def _reason_with_model(
        self, ranked_papers: list[RankedPaper], plan: ResearchPlan
    ) -> DigestInsights:
        """Call Bedrock once for the whole shortlist (cheapest token shape)."""
        papers_block = "\n".join(
            prompts.format_paper_block(
                r.paper.paper_id,
                r.paper.title,
                r.paper.abstract or "(abstract unavailable — reason from the title)",
            )
            for r in ranked_papers
        )
        try:
            payload = self._bedrock.invoke_json(
                prompts.REASONER_SYSTEM,
                prompts.REASONER_USER.format(
                    topic=plan.topic,
                    interests=", ".join(self._interests),
                    paper_count=len(ranked_papers),
                    papers_block=papers_block,
                ),
            )
            insights = DigestInsights.model_validate(payload)
            logger.info(
                "Reasoner produced %d insights (next topic: '%s').",
                len(insights.insights), insights.next_topic_suggestion,
            )
            return insights
        except (ValueError, ValidationError, RuntimeError) as exc:
            logger.warning("Reasoner LLM failed (%s); using fallback insights.", exc)
            return DigestInsights(insights=[], next_topic_suggestion="")

    @staticmethod
    def _fallback_insight(ranked: RankedPaper) -> PaperInsight:
        """Abstract-derived insight used when the model omitted a paper."""
        paper = ranked.paper
        summary = paper.abstract[:400] if paper.abstract else (
            f"New {paper.source.value} publication: {paper.title}."
        )
        return PaperInsight(
            paper_id=paper.paper_id,
            summary=summary,
            why_it_matters=(
                "Matched today's research focus"
                + (f" on: {', '.join(ranked.relevance_hits)}." if ranked.relevance_hits else ".")
            ),
            key_findings=[],
            recommended_audience="Readers following this research area",
            reading_time_minutes=15,
        )
