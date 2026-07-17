"""AWS Lambda entry point for ResearchPilot AI.

Purpose:
    Pure orchestration: initialize dependencies, execute the agent workflow
    (plan → retrieve → rank → reason → report → send → remember), catch and
    log failures. All business logic lives in the service modules.

Inputs:
    EventBridge Scheduler event (payload unused — the agent is autonomous).

Outputs:
    A JSON-serialisable result summary for CloudWatch.

Exceptions:
    Re-raises after logging so failed runs are visible to Lambda metrics
    and can trigger alarms/retries.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import boto3

from bedrock_client import BedrockClient
from config import AppConfig
from email_service import EmailService
from memory import Memory
from models import RunRecord
from planner import Planner
from ranking import RankingEngine
from reporter import Reporter
from retriever import Retriever
from summarizer import Reasoner
from utils import get_logger

logger = get_logger(__name__)


def _build_services(config: AppConfig) -> dict[str, Any]:
    """Wire concrete AWS clients into the service graph (composition root)."""
    bedrock = BedrockClient(
        boto3.client("bedrock-runtime", region_name=config.aws_region),
        config.bedrock_model_id,
    )
    table = boto3.resource("dynamodb", region_name=config.aws_region).Table(config.table_name)
    return {
        "planner": Planner(bedrock, config.user_interests),
        "retriever": Retriever.default(config.max_results_per_source),
        "ranking": RankingEngine(config.user_interests, config.recency_window_days),
        "reasoner": Reasoner(bedrock, config.user_interests),
        "reporter": Reporter(),
        "email": EmailService(
            boto3.client("ses", region_name=config.aws_region),
            config.sender_email,
            config.recipient_email,
        ),
        "memory": Memory(table),
    }


def run_agent(config: AppConfig, services: dict[str, Any]) -> dict[str, Any]:
    """Execute one full agent cycle.

    Args:
        config: Validated runtime configuration.
        services: Service graph from :func:`_build_services` (injectable in tests).

    Returns:
        Run summary: date, topic, paper count, SES message id.

    Raises:
        RuntimeError: when no papers can be retrieved or none survive ranking.
    """
    today = datetime.now(timezone.utc).date()
    memory: Memory = services["memory"]

    # 1. Remember — load agent memory.
    history = memory.get_recent_runs(config.history_lookback_runs)
    seen_ids = memory.get_seen_paper_ids()

    # 2. Plan — decide today's focus.
    plan = services["planner"].plan(history, today)

    # 3. Retrieve — collect candidate papers.
    papers = services["retriever"].retrieve(plan)

    # 4. Rank — dedupe, filter history, score, select.
    ranked = services["ranking"].rank(
        papers, plan, seen_ids, top_n=config.max_papers_in_digest
    )
    if not ranked:
        raise RuntimeError(
            "Every retrieved paper was already recommended; nothing new to report."
        )

    # 5. Reason — structured insights per paper + next-topic suggestion.
    digest = services["reasoner"].analyse(ranked, plan, today)

    # 6. Report + act — render and send the briefing.
    reporter: Reporter = services["reporter"]
    message_id = services["email"].send_digest(
        reporter.build_subject(digest),
        reporter.build_html(digest),
        reporter.build_text(digest),
    )

    # 7. Persist — update memory only after the email is actually sent.
    recommended = {item.ranked.paper.paper_id: item.ranked.paper.title
                   for item in digest.all_papers}
    memory.save_recommended_papers(recommended, today.isoformat())
    memory.save_run(
        RunRecord(
            run_date=today.isoformat(),
            topic=plan.topic,
            keywords=plan.keywords,
            recommended_paper_ids=list(recommended.keys()),
            recommended_titles=list(recommended.values()),
            next_topic_suggestion=digest.next_topic_suggestion,
        )
    )

    return {
        "run_date": today.isoformat(),
        "topic": plan.topic,
        "papers_recommended": len(recommended),
        "ses_message_id": message_id,
    }


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entry point invoked by EventBridge Scheduler.

    Args:
        event: Scheduler event (content ignored by design).
        context: Lambda context object.

    Returns:
        ``{"status": "ok", ...summary}`` on success.

    Raises:
        Exception: re-raised after logging so the invocation is marked failed.
    """
    logger.info("ResearchPilot AI starting (request_id=%s).",
                getattr(context, "aws_request_id", "local"))
    try:
        config = AppConfig.from_env()
        services = _build_services(config)
        summary = run_agent(config, services)
        logger.info("Execution completed: %s", summary)
        return {"status": "ok", **summary}
    except Exception:
        logger.exception("ResearchPilot AI run failed.")
        raise
