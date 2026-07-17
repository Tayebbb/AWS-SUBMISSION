"""Memory service — DynamoDB persistence for the agent.

Purpose:
    Give the agent long-term memory: which papers were already recommended
    (never repeat one) and what each daily run covered (feeds the Planner).

Storage model (single table, on-demand billing):
    * ``pk = "PAPER#<paper_id>"``  — one item per recommended paper, with a
      90-day TTL so the table stays tiny and free.
    * ``pk = "RUN#<iso-date>"``    — one item per execution, storing the plan
      and recommendations for Planner context.

Inputs/Outputs:
    Domain models in, domain models out; all DynamoDB details stay here.

Exceptions:
    Read failures degrade gracefully (empty history is safe); write failures
    are retried then raised, because losing memory would cause repeats.
"""

from __future__ import annotations

import time
from typing import Any

from botocore.exceptions import ClientError

from models import RunRecord
from utils import get_logger, retry

logger = get_logger(__name__)

_PAPER_PREFIX = "PAPER#"
_RUN_PREFIX = "RUN#"
_PAPER_TTL_SECONDS = 90 * 24 * 3600


class Memory:
    """DynamoDB-backed persistence for papers and run history."""

    def __init__(self, table: Any) -> None:
        """
        Args:
            table: A ``boto3.resource("dynamodb").Table(...)`` instance.
        """
        self._table = table

    # ------------------------------------------------------------------ reads

    def get_seen_paper_ids(self) -> set[str]:
        """Return ids of every paper previously recommended.

        Returns:
            Set of ``paper_id`` strings; empty set on scan failure (the run
            proceeds — worst case a paper repeats once).
        """
        try:
            ids: set[str] = set()
            scan_kwargs: dict[str, Any] = {
                "ProjectionExpression": "pk",
                "FilterExpression": "begins_with(pk, :prefix)",
                "ExpressionAttributeValues": {":prefix": _PAPER_PREFIX},
            }
            while True:
                page = self._table.scan(**scan_kwargs)
                ids.update(
                    item["pk"][len(_PAPER_PREFIX):] for item in page.get("Items", [])
                )
                last_key = page.get("LastEvaluatedKey")
                if not last_key:
                    break
                scan_kwargs["ExclusiveStartKey"] = last_key
            logger.info("Memory: %d previously recommended papers.", len(ids))
            return ids
        except ClientError as exc:
            logger.error("Memory read (seen papers) failed: %s", exc)
            return set()

    def get_recent_runs(self, limit: int) -> list[RunRecord]:
        """Return the most recent run records, newest first.

        Args:
            limit: Maximum number of records.

        Returns:
            Up to ``limit`` :class:`RunRecord` items; empty list on failure.
        """
        try:
            items: list[dict[str, Any]] = []
            scan_kwargs: dict[str, Any] = {
                "FilterExpression": "begins_with(pk, :prefix)",
                "ExpressionAttributeValues": {":prefix": _RUN_PREFIX},
            }
            while True:
                page = self._table.scan(**scan_kwargs)
                items.extend(page.get("Items", []))
                last_key = page.get("LastEvaluatedKey")
                if not last_key:
                    break
                scan_kwargs["ExclusiveStartKey"] = last_key
            items.sort(key=lambda item: str(item.get("run_date", "")), reverse=True)
            records = [
                RunRecord(
                    run_date=str(item["run_date"]),
                    topic=str(item.get("topic", "")),
                    keywords=list(item.get("keywords", [])),
                    recommended_paper_ids=list(item.get("recommended_paper_ids", [])),
                    recommended_titles=list(item.get("recommended_titles", [])),
                    next_topic_suggestion=str(item.get("next_topic_suggestion", "")),
                )
                for item in items[:limit]
            ]
            logger.info("Memory: loaded %d recent run records.", len(records))
            return records
        except ClientError as exc:
            logger.error("Memory read (runs) failed: %s", exc)
            return []

    # ----------------------------------------------------------------- writes

    @retry(attempts=3, base_delay_seconds=1.0, retriable=(ClientError,))
    def save_recommended_papers(self, paper_ids_to_titles: dict[str, str], run_date: str) -> None:
        """Persist recommended papers so they are never repeated.

        Args:
            paper_ids_to_titles: Mapping of paper id → title.
            run_date: ISO date of the run that recommended them.

        Raises:
            botocore.exceptions.ClientError: if writes fail after retries.
        """
        expires_at = int(time.time()) + _PAPER_TTL_SECONDS
        with self._table.batch_writer() as batch:
            for paper_id, title in paper_ids_to_titles.items():
                batch.put_item(
                    Item={
                        "pk": f"{_PAPER_PREFIX}{paper_id}",
                        "title": title,
                        "run_date": run_date,
                        "expires_at": expires_at,
                    }
                )
        logger.info("Memory: stored %d recommended papers.", len(paper_ids_to_titles))

    @retry(attempts=3, base_delay_seconds=1.0, retriable=(ClientError,))
    def save_run(self, record: RunRecord) -> None:
        """Persist one execution record.

        Args:
            record: The completed run's summary.

        Raises:
            botocore.exceptions.ClientError: if the write fails after retries.
        """
        self._table.put_item(
            Item={
                "pk": f"{_RUN_PREFIX}{record.run_date}",
                "run_date": record.run_date,
                "topic": record.topic,
                "keywords": record.keywords,
                "recommended_paper_ids": record.recommended_paper_ids,
                "recommended_titles": record.recommended_titles,
                "next_topic_suggestion": record.next_topic_suggestion,
                "completed_at": record.completed_at.isoformat(),
            }
        )
        logger.info("Memory: stored run record for %s.", record.run_date)
