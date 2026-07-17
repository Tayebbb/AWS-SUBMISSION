"""Unit tests for the Memory service using a fake DynamoDB table."""

from datetime import datetime, timezone
from unittest.mock import MagicMock

from memory import Memory
from models import RunRecord


class FakeBatchWriter:
    def __init__(self, sink: list[dict]) -> None:
        self._sink = sink

    def __enter__(self) -> "FakeBatchWriter":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def put_item(self, Item: dict) -> None:
        self._sink.append(Item)


class FakeTable:
    """Minimal in-memory stand-in for a boto3 DynamoDB Table."""

    def __init__(self) -> None:
        self.items: list[dict] = []

    def scan(self, **kwargs) -> dict:
        prefix = kwargs.get("ExpressionAttributeValues", {}).get(":prefix", "")
        matched = [item for item in self.items if str(item.get("pk", "")).startswith(prefix)]
        return {"Items": matched}

    def put_item(self, Item: dict) -> None:
        self.items.append(Item)

    def batch_writer(self) -> FakeBatchWriter:
        return FakeBatchWriter(self.items)


class TestSeenPapers:
    def test_round_trip(self):
        memory = Memory(FakeTable())
        memory.save_recommended_papers({"arxiv:1": "Title A", "pubmed:2": "Title B"}, "2026-07-18")
        assert memory.get_seen_paper_ids() == {"arxiv:1", "pubmed:2"}

    def test_paper_items_carry_ttl(self):
        table = FakeTable()
        Memory(table).save_recommended_papers({"arxiv:1": "Title"}, "2026-07-18")
        assert table.items[0]["expires_at"] > 0

    def test_read_failure_degrades_to_empty_set(self):
        from botocore.exceptions import ClientError

        broken = MagicMock()
        broken.scan.side_effect = ClientError({"Error": {"Code": "500"}}, "Scan")
        assert Memory(broken).get_seen_paper_ids() == set()


class TestRunRecords:
    def test_round_trip_newest_first(self):
        memory = Memory(FakeTable())
        for day in ("2026-07-16", "2026-07-18", "2026-07-17"):
            memory.save_run(
                RunRecord(
                    run_date=day,
                    topic=f"topic-{day}",
                    keywords=["k"],
                    recommended_paper_ids=["arxiv:1"],
                    recommended_titles=["T"],
                    completed_at=datetime.now(timezone.utc),
                )
            )
        runs = memory.get_recent_runs(limit=2)
        assert [r.run_date for r in runs] == ["2026-07-18", "2026-07-17"]

    def test_limit_respected(self):
        memory = Memory(FakeTable())
        for i in range(5):
            memory.save_run(RunRecord(run_date=f"2026-07-1{i}", topic="t"))
        assert len(memory.get_recent_runs(limit=3)) == 3
