"""Reporter service — renders the digest as a responsive HTML email.

Purpose:
    Pure presentation: transform a :class:`models.Digest` into inline-CSS
    HTML that renders well in Gmail/Outlook/mobile clients, plus a plain-text
    alternative for accessibility and spam-score hygiene.

Inputs:
    A :class:`models.Digest`.

Outputs:
    ``(subject, html_body, text_body)`` strings. No I/O, fully testable.
"""

from __future__ import annotations

import html

from models import Digest, RecommendedPaper
from utils import get_logger

logger = get_logger(__name__)

_ACCENT = "#1a73e8"
_DARK = "#202124"
_MUTED = "#5f6368"
_BG = "#f5f7fa"

_DIFFICULTY_BADGES = {
    "beginner": ("#e6f4ea", "#137333"),
    "intermediate": ("#fef7e0", "#b06000"),
    "advanced": ("#fce8e6", "#c5221f"),
}


class Reporter:
    """Builds the morning briefing email content."""

    def build_subject(self, digest: Digest) -> str:
        """Return the email subject line."""
        return f"ResearchPilot AI — {digest.plan.topic} ({digest.run_date})"

    def build_text(self, digest: Digest) -> str:
        """Return the plain-text alternative body."""
        lines = [
            f"ResearchPilot AI — Morning Briefing — {digest.run_date}",
            f"Today's focus: {digest.plan.topic}",
            "",
        ]
        for index, item in enumerate(digest.all_papers, start=1):
            paper, insight = item.ranked.paper, item.insight
            lines += [
                f"{index}. {paper.title}",
                f"   {paper.url}",
                f"   Summary: {insight.summary}",
                f"   Why it matters: {insight.why_it_matters}",
                f"   Difficulty: {insight.difficulty.value} | "
                f"Reading time: ~{insight.reading_time_minutes} min",
                "",
            ]
        if digest.next_topic_suggestion:
            lines.append(f"Next learning recommendation: {digest.next_topic_suggestion}")
        return "\n".join(lines)

    def build_html(self, digest: Digest) -> str:
        """Return the responsive HTML body.

        Args:
            digest: The fully assembled digest.

        Returns:
            A complete HTML document with inline styles only.
        """
        top_html = (
            self._paper_card(digest.top_recommendation, is_top=True)
            if digest.top_recommendation
            else "<p>No new papers matched today's focus.</p>"
        )
        others_html = "".join(
            self._paper_card(item, is_top=False) for item in digest.other_papers
        )
        next_topic_html = (
            f"""
            <div style="background:#e8f0fe;border-radius:8px;padding:16px 20px;margin-top:24px;">
              <p style="margin:0;color:{_ACCENT};font-weight:bold;font-size:14px;">
                🧭 Next learning recommendation</p>
              <p style="margin:6px 0 0;color:{_DARK};font-size:14px;">
                {html.escape(digest.next_topic_suggestion)}</p>
            </div>"""
            if digest.next_topic_suggestion
            else ""
        )
        rationale = (
            f"""<p style="margin:6px 0 0;color:{_MUTED};font-size:13px;">
                 {html.escape(digest.plan.rationale)}</p>"""
            if digest.plan.rationale
            else ""
        )

        logger.info("Rendered HTML digest with %d papers.", len(digest.all_papers))
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>ResearchPilot AI Briefing</title>
</head>
<body style="margin:0;padding:0;background:{_BG};
             font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
  <div style="max-width:640px;margin:0 auto;padding:24px 12px;">

    <div style="background:{_ACCENT};border-radius:12px 12px 0 0;padding:28px 24px;">
      <h1 style="margin:0;color:#ffffff;font-size:22px;">🔬 ResearchPilot AI</h1>
      <p style="margin:6px 0 0;color:#d2e3fc;font-size:14px;">
        Your autonomous research briefing — {html.escape(digest.run_date)}</p>
    </div>

    <div style="background:#ffffff;padding:24px;border-radius:0 0 12px 12px;">

      <div style="border-left:4px solid {_ACCENT};padding:4px 16px;margin-bottom:24px;">
        <p style="margin:0;color:{_MUTED};font-size:12px;text-transform:uppercase;
                  letter-spacing:1px;">Today's focus</p>
        <p style="margin:4px 0 0;color:{_DARK};font-size:18px;font-weight:bold;">
          {html.escape(digest.plan.topic)}</p>
        {rationale}
      </div>

      <p style="color:{_MUTED};font-size:12px;text-transform:uppercase;letter-spacing:1px;
                margin:0 0 12px;">⭐ Top recommendation</p>
      {top_html}

      {f'<p style="color:{_MUTED};font-size:12px;text-transform:uppercase;letter-spacing:1px;margin:28px 0 12px;">More papers worth scanning</p>{others_html}' if others_html else ''}

      {next_topic_html}
    </div>

    <p style="text-align:center;color:{_MUTED};font-size:12px;margin-top:20px;">
      Generated autonomously by ResearchPilot AI · AWS Lambda + Amazon Bedrock<br>
      Sources: arXiv &amp; PubMed · Built for the AWS Weekend Agent Challenge
    </p>
  </div>
</body>
</html>"""

    def _paper_card(self, item: RecommendedPaper, *, is_top: bool) -> str:
        """Render one paper as an email-safe card."""
        paper, insight = item.ranked.paper, item.insight
        badge_bg, badge_fg = _DIFFICULTY_BADGES.get(
            insight.difficulty.value, _DIFFICULTY_BADGES["intermediate"]
        )
        border = f"2px solid {_ACCENT}" if is_top else "1px solid #dadce0"
        findings = "".join(
            f'<li style="margin:2px 0;color:{_DARK};font-size:13px;">{html.escape(f)}</li>'
            for f in insight.key_findings[:4]
        )
        findings_html = (
            f'<p style="margin:10px 0 4px;color:{_DARK};font-size:13px;font-weight:bold;">'
            f'Key findings</p><ul style="margin:0;padding-left:20px;">{findings}</ul>'
            if findings
            else ""
        )
        authors = ", ".join(paper.authors[:4]) + ("…" if len(paper.authors) > 4 else "")

        return f"""
      <div style="border:{border};border-radius:10px;padding:18px 20px;margin-bottom:14px;">
        <a href="{html.escape(paper.url)}"
           style="color:{_ACCENT};font-size:16px;font-weight:bold;text-decoration:none;">
          {html.escape(paper.title)}</a>
        <p style="margin:6px 0 0;color:{_MUTED};font-size:12px;">
          {html.escape(authors)} · {html.escape(paper.source.value)} ·
          {paper.published_at.strftime('%b %d, %Y')}</p>

        <p style="margin:12px 0 0;color:{_DARK};font-size:14px;line-height:1.55;">
          {html.escape(insight.summary)}</p>

        <p style="margin:10px 0 0;color:{_DARK};font-size:13px;line-height:1.5;">
          <strong>Why it matters:</strong> {html.escape(insight.why_it_matters)}</p>
        {findings_html}

        <p style="margin:12px 0 0;">
          <span style="background:{badge_bg};color:{badge_fg};border-radius:12px;
                       padding:3px 10px;font-size:12px;font-weight:bold;">
            {html.escape(insight.difficulty.value)}</span>
          <span style="color:{_MUTED};font-size:12px;margin-left:8px;">
            ⏱ ~{insight.reading_time_minutes} min</span>
          {f'<span style="color:{_MUTED};font-size:12px;margin-left:8px;">👥 {html.escape(insight.recommended_audience)}</span>' if insight.recommended_audience else ''}
        </p>
      </div>"""
