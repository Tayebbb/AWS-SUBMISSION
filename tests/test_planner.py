"""Unit tests for the Planner (mocked Bedrock, fallback behaviour)."""

from datetime import date
from unittest.mock import MagicMock

from models import RunRecord
from planner import Planner

TODAY = date(2026, 7, 18)
INTERESTS = ["llm agents", "serverless computing", "protein folding"]


def make_history() -> list[RunRecord]:
    return [
        RunRecord(
            run_date="2026-07-17",
            topic="llm agents",
            keywords=["agents"],
            recommended_paper_ids=["arxiv:1"],
            recommended_titles=["Some paper"],
            next_topic_suggestion="tool-use benchmarks",
        )
    ]


class TestPlannerWithModel:
    def test_returns_validated_plan_from_model_json(self):
        bedrock = MagicMock()
        bedrock.invoke_json.return_value = {
            "topic": "tool-use benchmarks",
            "keywords": ["tool use", "LLM evaluation"],
            "avoid_topics": ["llm agents"],
            "rationale": "Follows yesterday's suggestion.",
        }
        plan = Planner(bedrock, INTERESTS).plan(make_history(), TODAY)
        assert plan.topic == "tool-use benchmarks"
        assert plan.keywords == ["tool use", "LLM evaluation"]

    def test_history_is_included_in_prompt(self):
        bedrock = MagicMock()
        bedrock.invoke_json.return_value = {"topic": "x", "keywords": ["x"]}
        Planner(bedrock, INTERESTS).plan(make_history(), TODAY)
        user_prompt = bedrock.invoke_json.call_args.args[1]
        assert "2026-07-17" in user_prompt
        assert "tool-use benchmarks" in user_prompt


class TestPlannerFallback:
    def test_falls_back_when_model_returns_garbage(self):
        bedrock = MagicMock()
        bedrock.invoke_json.side_effect = ValueError("no JSON found")
        plan = Planner(bedrock, INTERESTS).plan(make_history(), TODAY)
        assert plan.topic in INTERESTS
        assert plan.keywords  # never empty

    def test_fallback_avoids_recently_covered_topics(self):
        bedrock = MagicMock()
        bedrock.invoke_json.side_effect = RuntimeError("bedrock down")
        plan = Planner(bedrock, INTERESTS).plan(make_history(), TODAY)
        assert plan.topic != "llm agents"  # covered yesterday

    def test_fallback_when_model_returns_empty_topic(self):
        bedrock = MagicMock()
        bedrock.invoke_json.return_value = {"topic": "  ", "keywords": []}
        plan = Planner(bedrock, INTERESTS).plan([], TODAY)
        assert plan.topic in INTERESTS
