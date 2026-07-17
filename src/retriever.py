"""Retriever service — collects candidate papers from free academic APIs.

Purpose:
    Query arXiv (primary) and PubMed (secondary) for papers matching the
    Planner's keywords. Retrieval only: no summarising, no ranking.

Inputs:
    A :class:`models.ResearchPlan` and per-source result limits.

Outputs:
    ``list[models.Paper]`` (possibly containing cross-source duplicates —
    deduplication is the Ranking stage's job).

Exceptions:
    Individual provider failures are logged and tolerated; the retriever
    only raises if *every* provider fails, since an empty corpus makes the
    rest of the pipeline pointless.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

import feedparser
import requests

from models import Paper, PaperSource, ResearchPlan
from utils import get_logger, retry

logger = get_logger(__name__)

_HTTP_TIMEOUT_SECONDS = 20
_USER_AGENT = "ResearchPilotAI/1.0 (autonomous research advisor; AWS Lambda)"

ARXIV_API_URL = "https://export.arxiv.org/api/query"
PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"


class PaperProvider(Protocol):
    """Interface every paper source implements."""

    name: str

    def search(self, keywords: list[str], max_results: int) -> list[Paper]:
        """Return papers matching the keywords, newest first."""
        ...


class ArxivProvider:
    """arXiv Atom API provider (no API key required)."""

    name = "arXiv"

    def __init__(self, session: requests.Session) -> None:
        self._session = session

    @retry(attempts=3, base_delay_seconds=2.0, retriable=(requests.RequestException,))
    def search(self, keywords: list[str], max_results: int) -> list[Paper]:
        """Search arXiv for recent papers matching any keyword.

        Args:
            keywords: Planner keywords; OR-combined over title and abstract.
            max_results: Maximum entries to request.

        Returns:
            Parsed :class:`Paper` list sorted by submission date (newest first).

        Raises:
            requests.RequestException: if all retry attempts fail.
        """
        query = " OR ".join(f'(ti:"{kw}" OR abs:"{kw}")' for kw in keywords)
        response = self._session.get(
            ARXIV_API_URL,
            params={
                "search_query": query,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
                "start": 0,
                "max_results": max_results,
            },
            timeout=_HTTP_TIMEOUT_SECONDS,
            headers={"User-Agent": _USER_AGENT},
        )
        response.raise_for_status()
        return self._parse_feed(response.text)

    @staticmethod
    def _parse_feed(atom_xml: str) -> list[Paper]:
        """Convert an arXiv Atom feed into domain models."""
        feed = feedparser.parse(atom_xml)
        papers: list[Paper] = []
        for entry in feed.entries:
            arxiv_id = entry.get("id", "").rsplit("/", 1)[-1]
            if not arxiv_id:
                continue
            published = entry.get("published", "")
            try:
                published_at = datetime.strptime(published, "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=timezone.utc
                )
            except ValueError:
                published_at = datetime.now(timezone.utc)
            papers.append(
                Paper(
                    paper_id=f"arxiv:{arxiv_id}",
                    title=entry.get("title", ""),
                    abstract=entry.get("summary", ""),
                    authors=[author.get("name", "") for author in entry.get("authors", [])],
                    url=entry.get("link", f"https://arxiv.org/abs/{arxiv_id}"),
                    source=PaperSource.ARXIV,
                    published_at=published_at,
                )
            )
        return papers


class PubMedProvider:
    """PubMed E-utilities provider (esearch + esummary, no API key)."""

    name = "PubMed"

    def __init__(self, session: requests.Session) -> None:
        self._session = session

    @retry(attempts=3, base_delay_seconds=2.0, retriable=(requests.RequestException,))
    def search(self, keywords: list[str], max_results: int) -> list[Paper]:
        """Search PubMed for recent papers matching any keyword.

        Args:
            keywords: Planner keywords; OR-combined.
            max_results: Maximum ids to fetch summaries for.

        Returns:
            Parsed :class:`Paper` list (PubMed has no abstracts in esummary;
            titles and metadata still support ranking and reasoning).

        Raises:
            requests.RequestException: if all retry attempts fail.
        """
        term = " OR ".join(f'"{kw}"[Title/Abstract]' for kw in keywords)
        search_response = self._session.get(
            PUBMED_ESEARCH_URL,
            params={
                "db": "pubmed",
                "term": term,
                "retmax": max_results,
                "sort": "pub_date",
                "retmode": "json",
            },
            timeout=_HTTP_TIMEOUT_SECONDS,
            headers={"User-Agent": _USER_AGENT},
        )
        search_response.raise_for_status()
        id_list: list[str] = (
            search_response.json().get("esearchresult", {}).get("idlist", [])
        )
        if not id_list:
            return []

        summary_response = self._session.get(
            PUBMED_ESUMMARY_URL,
            params={"db": "pubmed", "id": ",".join(id_list), "retmode": "json"},
            timeout=_HTTP_TIMEOUT_SECONDS,
            headers={"User-Agent": _USER_AGENT},
        )
        summary_response.raise_for_status()
        return self._parse_summaries(summary_response.json())

    @staticmethod
    def _parse_summaries(payload: dict) -> list[Paper]:
        """Convert an esummary JSON payload into domain models."""
        result = payload.get("result", {})
        papers: list[Paper] = []
        for pmid in result.get("uids", []):
            item = result.get(pmid, {})
            title = item.get("title", "").strip()
            if not title:
                continue
            published_at = _parse_pubmed_date(item.get("pubdate", ""))
            papers.append(
                Paper(
                    paper_id=f"pubmed:{pmid}",
                    title=title,
                    abstract="",  # esummary carries no abstract; acceptable for ranking
                    authors=[a.get("name", "") for a in item.get("authors", [])][:10],
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    source=PaperSource.PUBMED,
                    published_at=published_at,
                )
            )
        return papers


def _parse_pubmed_date(raw: str) -> datetime:
    """Parse PubMed's loose date formats ('2026 Jul 12', '2026 Jul', '2026')."""
    for fmt in ("%Y %b %d", "%Y %b", "%Y"):
        try:
            return datetime.strptime(raw.strip(), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return datetime.now(timezone.utc)


class Retriever:
    """Fans a research plan out to all providers and merges the results."""

    def __init__(self, providers: list[PaperProvider], max_results_per_source: int) -> None:
        """
        Args:
            providers: Ordered provider list (arXiv first by convention).
            max_results_per_source: Per-provider result cap.
        """
        self._providers = providers
        self._max_results = max_results_per_source

    @classmethod
    def default(cls, max_results_per_source: int) -> "Retriever":
        """Build the production retriever (arXiv + PubMed on one session)."""
        session = requests.Session()
        return cls([ArxivProvider(session), PubMedProvider(session)], max_results_per_source)

    def retrieve(self, plan: ResearchPlan) -> list[Paper]:
        """Collect papers from every provider for the given plan.

        Args:
            plan: Today's research plan.

        Returns:
            Combined paper list across providers.

        Raises:
            RuntimeError: if every provider fails or returns nothing.
        """
        papers: list[Paper] = []
        failures = 0
        for provider in self._providers:
            logger.info("Searching %s…", provider.name)
            try:
                found = provider.search(plan.keywords, self._max_results)
                logger.info("%s returned %d papers.", provider.name, len(found))
                papers.extend(found)
            except Exception as exc:  # provider isolation: one failure ≠ no briefing
                failures += 1
                logger.error("%s search failed: %s", provider.name, exc)
        if not papers:
            raise RuntimeError(
                f"No papers retrieved ({failures}/{len(self._providers)} providers failed)."
            )
        return papers
