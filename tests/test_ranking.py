"""Unit tests for the deterministic ranking engine."""

from datetime import datetime, timedelta, timezone

from models import Paper, PaperSource, ResearchPlan
from ranking import RankingEngine

NOW = datetime(2026, 7, 18, 7, 0, tzinfo=timezone.utc)


def make_paper(pid: str, title: str, abstract: str = "", days_old: int = 1,
               source: PaperSource = PaperSource.ARXIV) -> Paper:
    return Paper(
        paper_id=pid,
        title=title,
        abstract=abstract,
        url=f"https://example.org/{pid}",
        source=source,
        published_at=NOW - timedelta(days=days_old),
    )


PLAN = ResearchPlan(topic="LLM agents", keywords=["agent", "planning"], avoid_topics=["survey"])


def engine() -> RankingEngine:
    return RankingEngine(user_interests=["machine learning"], recency_window_days=14)


class TestFiltering:
    def test_excludes_previously_seen_papers(self):
        papers = [make_paper("arxiv:1", "Agent planning"), make_paper("arxiv:2", "Agent memory")]
        result = engine().rank(papers, PLAN, seen_paper_ids={"arxiv:1"}, top_n=5, now=NOW)
        assert [r.paper.paper_id for r in result] == ["arxiv:2"]

    def test_dedupes_same_title_across_sources(self):
        papers = [
            make_paper("arxiv:1", "Agent Planning at Scale!"),
            make_paper("pubmed:9", "agent planning at scale", source=PaperSource.PUBMED),
        ]
        result = engine().rank(papers, PLAN, set(), top_n=5, now=NOW)
        assert len(result) == 1
        assert result[0].paper.paper_id == "arxiv:1"  # first provider wins

    def test_caps_at_top_n(self):
        papers = [make_paper(f"arxiv:{i}", f"agent paper {i}") for i in range(10)]
        assert len(engine().rank(papers, PLAN, set(), top_n=3, now=NOW)) == 3


class TestScoring:
    def test_title_keyword_outranks_abstract_keyword(self):
        title_hit = make_paper("arxiv:t", "Deep agent systems")
        abstract_hit = make_paper("arxiv:a", "Deep systems", abstract="an agent approach")
        result = engine().rank([abstract_hit, title_hit], PLAN, set(), top_n=2, now=NOW)
        assert result[0].paper.paper_id == "arxiv:t"

    def test_newer_paper_outranks_older_with_same_relevance(self):
        new = make_paper("arxiv:new", "agent planning alpha", days_old=1)
        old = make_paper("arxiv:old", "agent planning beta", days_old=13)
        result = engine().rank([old, new], PLAN, set(), top_n=2, now=NOW)
        assert result[0].paper.paper_id == "arxiv:new"

    def test_avoid_topic_penalised(self):
        clean = make_paper("arxiv:c", "agent planning methods")
        avoided = make_paper("arxiv:s", "agent planning survey")
        result = engine().rank([avoided, clean], PLAN, set(), top_n=2, now=NOW)
        assert result[0].paper.paper_id == "arxiv:c"

    def test_relevance_hits_recorded(self):
        paper = make_paper("arxiv:1", "Planning with agent teams")
        result = engine().rank([paper], PLAN, set(), top_n=1, now=NOW)
        assert result[0].relevance_hits == ["agent", "planning"]

    def test_deterministic_ordering_on_score_ties(self):
        # Distinct titles, identical score and date -> tie broken by paper id.
        papers = [make_paper(f"arxiv:{i}", f"agent planning study {i}") for i in range(5)]
        first = engine().rank(papers, PLAN, set(), top_n=5, now=NOW)
        second = engine().rank(list(reversed(papers)), PLAN, set(), top_n=5, now=NOW)
        assert [r.paper.paper_id for r in first] == [r.paper.paper_id for r in second]
        assert len(first) == 5
