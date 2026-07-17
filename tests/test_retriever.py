"""Unit tests for retriever parsing and provider isolation (no network)."""

from unittest.mock import MagicMock

import pytest

from models import PaperSource, ResearchPlan
from retriever import ArxivProvider, PubMedProvider, Retriever, _parse_pubmed_date

PLAN = ResearchPlan(topic="LLM agents", keywords=["agent"])

ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2401.12345v1</id>
    <title>Agent   Planning
     at Scale</title>
    <summary>We study agent planning.</summary>
    <published>2026-07-15T12:00:00Z</published>
    <author><name>Ada Lovelace</name></author>
    <link href="http://arxiv.org/abs/2401.12345v1" rel="alternate"/>
  </entry>
</feed>"""

PUBMED_SUMMARY = {
    "result": {
        "uids": ["39012345"],
        "39012345": {
            "title": "Clinical agent trial results.",
            "pubdate": "2026 Jul 10",
            "authors": [{"name": "Turing A"}],
        },
    }
}


class TestArxivParsing:
    def test_parses_entry_and_normalises_whitespace(self):
        papers = ArxivProvider._parse_feed(ARXIV_ATOM)
        assert len(papers) == 1
        paper = papers[0]
        assert paper.paper_id == "arxiv:2401.12345v1"
        assert paper.title == "Agent Planning at Scale"
        assert paper.source == PaperSource.ARXIV
        assert paper.published_at.year == 2026
        assert paper.authors == ["Ada Lovelace"]


class TestPubMedParsing:
    def test_parses_summary_payload(self):
        papers = PubMedProvider._parse_summaries(PUBMED_SUMMARY)
        assert len(papers) == 1
        paper = papers[0]
        assert paper.paper_id == "pubmed:39012345"
        assert paper.url.endswith("/39012345/")
        assert paper.source == PaperSource.PUBMED

    @pytest.mark.parametrize("raw", ["2026 Jul 10", "2026 Jul", "2026"])
    def test_loose_date_formats(self, raw: str):
        assert _parse_pubmed_date(raw).year == 2026


class TestRetrieverIsolation:
    def test_one_failing_provider_does_not_kill_the_run(self):
        good = MagicMock()
        good.name = "Good"
        good.search.return_value = ArxivProvider._parse_feed(ARXIV_ATOM)
        bad = MagicMock()
        bad.name = "Bad"
        bad.search.side_effect = RuntimeError("boom")

        papers = Retriever([bad, good], max_results_per_source=10).retrieve(PLAN)
        assert len(papers) == 1

    def test_all_providers_failing_raises(self):
        bad = MagicMock()
        bad.name = "Bad"
        bad.search.side_effect = RuntimeError("boom")
        with pytest.raises(RuntimeError):
            Retriever([bad], max_results_per_source=10).retrieve(PLAN)
