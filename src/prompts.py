"""Prompt templates for ResearchPilot AI.

Purpose:
    Single source of truth for every Amazon Bedrock prompt. Keeping prompts
    here keeps the Planner/Reasoner code free of long strings and makes
    prompt iteration reviewable in one place.

Inputs:
    ``str.format`` parameters documented per template.

Outputs:
    Formatted prompt strings.
"""

from __future__ import annotations

PLANNER_SYSTEM = (
    "You are the planning module of an autonomous research advisor agent. "
    "Each morning you choose ONE focused research theme for today's literature "
    "scan. You must avoid repeating recent topics, favour variety across the "
    "user's interests, and produce precise search keywords that work well on "
    "arXiv and PubMed. Respond with a single JSON object and nothing else."
)

# Parameters: current_date, interests, history
PLANNER_USER = """Today's date: {current_date}

The user's long-term research interests:
{interests}

Recent runs of this agent (most recent first), showing what was already covered:
{history}

Choose today's research focus. Rules:
- Pick a specific sub-topic within the user's interests, not a broad umbrella term.
- Do NOT repeat a topic covered in the recent runs above; rotate across interests.
- If a previous run suggested a promising "next topic", strongly consider it.
- Provide 3 to 6 search keywords/phrases optimised for academic search APIs.
- List topics from recent history that today's search should avoid.

Return ONLY this JSON structure:
{{
  "topic": "specific focus for today",
  "keywords": ["keyword 1", "keyword 2", "keyword 3"],
  "avoid_topics": ["recently covered topic"],
  "rationale": "one sentence explaining the choice"
}}"""

REASONER_SYSTEM = (
    "You are the reasoning module of an autonomous research advisor agent. "
    "You receive candidate papers already ranked by relevance and produce a "
    "rigorous, plain-English analysis for a smart reader who is NOT a "
    "specialist. Be concrete and faithful to each abstract; never invent "
    "results. Respond with a single JSON object and nothing else."
)

# Parameters: topic, interests, papers_block, paper_count
REASONER_USER = """Today's research focus: {topic}
User's interests: {interests}

Analyse the following {paper_count} papers:

{papers_block}

For EACH paper return an insight object. Also suggest one follow-up topic the
agent should explore on a future day, building on today's findings.

Return ONLY this JSON structure:
{{
  "insights": [
    {{
      "paper_id": "exact id from the input",
      "summary": "2-3 plain-English sentences describing what the paper does",
      "why_it_matters": "1-2 sentences on practical or scientific impact",
      "key_findings": ["finding 1", "finding 2"],
      "difficulty": "beginner | intermediate | advanced",
      "recommended_audience": "who should read this",
      "reading_time_minutes": 15
    }}
  ],
  "next_topic_suggestion": "a specific follow-up topic for a future briefing"
}}"""


def format_paper_block(paper_id: str, title: str, abstract: str, max_abstract_chars: int = 900) -> str:
    """Render one paper as a compact block for the Reasoner prompt.

    Args:
        paper_id: Stable paper identifier the model must echo back.
        title: Paper title.
        abstract: Paper abstract (truncated to control token cost).
        max_abstract_chars: Truncation limit for the abstract.

    Returns:
        A formatted multi-line string.
    """
    abstract_text = abstract[:max_abstract_chars] + ("…" if len(abstract) > max_abstract_chars else "")
    return f"[{paper_id}]\nTitle: {title}\nAbstract: {abstract_text}\n"
