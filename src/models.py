"""Domain models for ResearchPilot AI.

Purpose:
    Central, strictly-typed data contracts shared by every service in the
    pipeline. All inter-module communication happens through these models.

Inputs/Outputs:
    Pure data structures (Pydantic models) — no I/O, no AWS dependencies.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class PaperSource(str, Enum):
    """Origin API of a retrieved paper."""

    ARXIV = "arxiv"
    PUBMED = "pubmed"


class Paper(BaseModel):
    """A research paper retrieved from an external provider."""

    paper_id: str = Field(..., description="Stable unique id, e.g. 'arxiv:2401.12345'.")
    title: str
    abstract: str = ""
    authors: list[str] = Field(default_factory=list)
    url: str
    source: PaperSource
    published_at: datetime

    @field_validator("title", "abstract", mode="before")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        """Collapse whitespace/newlines that arXiv embeds in feed text."""
        return " ".join(str(value or "").split())

    @property
    def normalized_title(self) -> str:
        """Lowercased alphanumeric title used for cross-source deduplication."""
        return "".join(ch for ch in self.title.lower() if ch.isalnum() or ch == " ").strip()


class ResearchPlan(BaseModel):
    """Output of the Planner: what the agent should focus on today."""

    topic: str
    keywords: list[str] = Field(default_factory=list, min_length=0, max_length=10)
    avoid_topics: list[str] = Field(default_factory=list)
    rationale: str = ""

    @field_validator("keywords", "avoid_topics", mode="before")
    @classmethod
    def _strip_items(cls, value: list[str]) -> list[str]:
        return [str(item).strip() for item in (value or []) if str(item).strip()]


class RankedPaper(BaseModel):
    """A paper with its deterministic ranking score attached."""

    paper: Paper
    score: float
    relevance_hits: list[str] = Field(
        default_factory=list, description="Keywords that matched title/abstract."
    )


class Difficulty(str, Enum):
    """Reader difficulty estimate produced by the Reasoner."""

    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class PaperInsight(BaseModel):
    """Structured reasoning output for a single paper."""

    paper_id: str
    summary: str
    why_it_matters: str
    key_findings: list[str] = Field(default_factory=list)
    difficulty: Difficulty = Difficulty.INTERMEDIATE
    recommended_audience: str = ""
    reading_time_minutes: int = Field(default=15, ge=1, le=180)


class DigestInsights(BaseModel):
    """Digest-level reasoning output covering all selected papers."""

    insights: list[PaperInsight]
    next_topic_suggestion: str = ""


class RecommendedPaper(BaseModel):
    """A ranked paper joined with its reasoning insight — ready to report."""

    ranked: RankedPaper
    insight: PaperInsight


class Digest(BaseModel):
    """Everything the Reporter needs to render the morning briefing."""

    run_date: str
    plan: ResearchPlan
    top_recommendation: Optional[RecommendedPaper] = None
    other_papers: list[RecommendedPaper] = Field(default_factory=list)
    next_topic_suggestion: str = ""

    @property
    def all_papers(self) -> list[RecommendedPaper]:
        return ([self.top_recommendation] if self.top_recommendation else []) + self.other_papers


class RunRecord(BaseModel):
    """Execution history entry persisted to DynamoDB and fed to the Planner."""

    run_date: str
    topic: str
    keywords: list[str] = Field(default_factory=list)
    recommended_paper_ids: list[str] = Field(default_factory=list)
    recommended_titles: list[str] = Field(default_factory=list)
    next_topic_suggestion: str = ""
    completed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
