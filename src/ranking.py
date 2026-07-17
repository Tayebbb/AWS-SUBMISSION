"""Ranking service — deterministic scoring, deduplication and selection.

Purpose:
    Turn the raw retrieval corpus into a small, high-quality candidate set:
    drop papers the agent has already recommended, collapse cross-source
    duplicates, score by keyword relevance + recency, and keep the top N.

Inputs:
    Raw ``list[Paper]``, the day's :class:`ResearchPlan`, user interests,
    and the set of previously seen paper ids from Memory.

Outputs:
    ``list[RankedPaper]`` sorted by descending score, capped at ``top_n``.

Design:
    Fully deterministic and side-effect free — same inputs, same output.
    No LLM involvement, which keeps ranking testable and free.
"""

from __future__ import annotations

from datetime import datetime, timezone

from models import Paper, RankedPaper, ResearchPlan
from utils import get_logger

logger = get_logger(__name__)

_KEYWORD_TITLE_WEIGHT = 3.0
_KEYWORD_ABSTRACT_WEIGHT = 1.0
_INTEREST_WEIGHT = 0.5
_RECENCY_MAX_BONUS = 2.0
_AVOID_TOPIC_PENALTY = 2.0


class RankingEngine:
    """Deterministic relevance/recency ranker."""

    def __init__(self, user_interests: list[str], recency_window_days: int) -> None:
        """
        Args:
            user_interests: Long-term interests (soft relevance signal).
            recency_window_days: Window over which the recency bonus decays
                linearly from max to zero.
        """
        self._interests = [i.lower() for i in user_interests]
        self._recency_window_days = max(recency_window_days, 1)

    def rank(
        self,
        papers: list[Paper],
        plan: ResearchPlan,
        seen_paper_ids: set[str],
        top_n: int,
        *,
        now: datetime | None = None,
    ) -> list[RankedPaper]:
        """Filter, dedupe, score and select the best papers.

        Args:
            papers: Raw retrieval output (may contain duplicates).
            plan: Today's plan supplying keywords and avoid-topics.
            seen_paper_ids: Ids already recommended in previous runs.
            top_n: Number of papers to keep.
            now: Injectable clock for deterministic tests.

        Returns:
            Top-N :class:`RankedPaper` sorted by descending score; ties broken
            by newest publication date, then by paper id for full determinism.
        """
        now = now or datetime.now(timezone.utc)

        fresh = [p for p in papers if p.paper_id not in seen_paper_ids]
        logger.info(
            "Ranking: %d retrieved, %d after history filter.", len(papers), len(fresh)
        )

        deduped = self._dedupe(fresh)
        logger.info("Ranking: %d after cross-source deduplication.", len(deduped))

        ranked = [self._score(paper, plan, now) for paper in deduped]
        ranked.sort(key=lambda r: (-r.score, -r.paper.published_at.timestamp(), r.paper.paper_id))
        selected = ranked[:top_n]
        for item in selected:
            logger.info("Selected %.2f — %s", item.score, item.paper.title[:90])
        return selected

    @staticmethod
    def _dedupe(papers: list[Paper]) -> list[Paper]:
        """Collapse duplicates by id and normalized title (arXiv wins on tie
        because providers are queried arXiv-first and abstracts are richer)."""
        seen_ids: set[str] = set()
        seen_titles: set[str] = set()
        unique: list[Paper] = []
        for paper in papers:
            title_key = paper.normalized_title
            if paper.paper_id in seen_ids or (title_key and title_key in seen_titles):
                continue
            seen_ids.add(paper.paper_id)
            if title_key:
                seen_titles.add(title_key)
            unique.append(paper)
        return unique

    def _score(self, paper: Paper, plan: ResearchPlan, now: datetime) -> RankedPaper:
        """Score one paper: keyword hits + interest hits + recency − penalties."""
        title = paper.title.lower()
        abstract = paper.abstract.lower()
        score = 0.0
        hits: list[str] = []

        for keyword in (kw.lower() for kw in plan.keywords):
            if keyword in title:
                score += _KEYWORD_TITLE_WEIGHT
                hits.append(keyword)
            elif keyword in abstract:
                score += _KEYWORD_ABSTRACT_WEIGHT
                hits.append(keyword)

        for interest in self._interests:
            if interest in title or interest in abstract:
                score += _INTEREST_WEIGHT

        for avoided in (t.lower() for t in plan.avoid_topics):
            if avoided and avoided in title:
                score -= _AVOID_TOPIC_PENALTY

        age_days = max((now - paper.published_at).total_seconds() / 86400.0, 0.0)
        recency_fraction = max(1.0 - age_days / self._recency_window_days, 0.0)
        score += _RECENCY_MAX_BONUS * recency_fraction

        return RankedPaper(paper=paper, score=round(score, 4), relevance_hits=sorted(set(hits)))
