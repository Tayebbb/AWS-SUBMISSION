"""Unit tests for the Reporter (pure HTML/text rendering)."""

from datetime import datetime, timezone

from models import (
    Difficulty,
    Digest,
    Paper,
    PaperInsight,
    PaperSource,
    RankedPaper,
    RecommendedPaper,
    ResearchPlan,
)
from reporter import Reporter


def make_recommended(pid: str = "arxiv:1", title: str = "Agents & Planning <b>") -> RecommendedPaper:
    paper = Paper(
        paper_id=pid,
        title=title,
        abstract="Abstract text",
        authors=["Ada Lovelace", "Alan Turing"],
        url="https://arxiv.org/abs/1",
        source=PaperSource.ARXIV,
        published_at=datetime(2026, 7, 17, tzinfo=timezone.utc),
    )
    insight = PaperInsight(
        paper_id=pid,
        summary="A concise summary.",
        why_it_matters="It matters a lot.",
        key_findings=["Finding one", "Finding two"],
        difficulty=Difficulty.ADVANCED,
        recommended_audience="ML engineers",
        reading_time_minutes=25,
    )
    return RecommendedPaper(ranked=RankedPaper(paper=paper, score=5.0), insight=insight)


def make_digest() -> Digest:
    return Digest(
        run_date="2026-07-18",
        plan=ResearchPlan(topic="LLM agents", keywords=["agents"], rationale="Rotation."),
        top_recommendation=make_recommended(),
        other_papers=[make_recommended(pid="arxiv:2", title="Second paper")],
        next_topic_suggestion="Multi-agent evaluation",
    )


class TestReporter:
    def test_subject_contains_topic_and_date(self):
        subject = Reporter().build_subject(make_digest())
        assert "LLM agents" in subject and "2026-07-18" in subject

    def test_html_escapes_untrusted_content(self):
        html_body = Reporter().build_html(make_digest())
        assert "<b>" not in html_body  # raw tag from title must be escaped
        assert "&lt;b&gt;" in html_body

    def test_html_includes_all_sections(self):
        html_body = Reporter().build_html(make_digest())
        for fragment in (
            "Today's focus", "Top recommendation", "Why it matters",
            "Multi-agent evaluation", "Key findings", "advanced", "~25 min",
        ):
            assert fragment in html_body, f"missing: {fragment}"

    def test_text_body_lists_every_paper(self):
        text = Reporter().build_text(make_digest())
        assert "1. Agents & Planning" in text
        assert "2. Second paper" in text
        assert "Next learning recommendation: Multi-agent evaluation" in text

    def test_html_handles_empty_digest(self):
        digest = Digest(
            run_date="2026-07-18",
            plan=ResearchPlan(topic="LLM agents", keywords=["agents"]),
        )
        html_body = Reporter().build_html(digest)
        assert "No new papers matched" in html_body
