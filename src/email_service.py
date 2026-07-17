"""Email delivery service — Amazon SES.

Purpose:
    Send the rendered briefing. Named ``email_service`` (not ``email``)
    deliberately: in Lambda's flat package layout a module called ``email``
    would shadow Python's stdlib ``email`` package, which botocore imports.

Inputs:
    Subject, HTML body, and plain-text body from the Reporter.

Outputs:
    The SES message id.

Exceptions:
    Retries throttling/transient SES errors, then raises — an unsent briefing
    is a failed run and must surface in CloudWatch alarms.
"""

from __future__ import annotations

from typing import Any

from botocore.exceptions import ClientError

from utils import get_logger, retry

logger = get_logger(__name__)


class EmailService:
    """Sends the daily digest through Amazon SES."""

    def __init__(self, ses_client: Any, sender: str, recipient: str) -> None:
        """
        Args:
            ses_client: A ``boto3.client("ses")`` instance.
            sender: Verified SES sender address.
            recipient: Digest recipient address.
        """
        self._ses = ses_client
        self._sender = sender
        self._recipient = recipient

    @retry(attempts=3, base_delay_seconds=2.0, retriable=(ClientError,))
    def send_digest(self, subject: str, html_body: str, text_body: str) -> str:
        """Send the briefing email.

        Args:
            subject: Email subject line.
            html_body: Responsive HTML body.
            text_body: Plain-text alternative.

        Returns:
            The SES ``MessageId``.

        Raises:
            botocore.exceptions.ClientError: if sending fails after retries.
        """
        logger.info("Sending email to %s…", self._recipient)
        response = self._ses.send_email(
            Source=self._sender,
            Destination={"ToAddresses": [self._recipient]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Html": {"Data": html_body, "Charset": "UTF-8"},
                    "Text": {"Data": text_body, "Charset": "UTF-8"},
                },
            },
        )
        message_id = response["MessageId"]
        logger.info("Email sent (MessageId=%s).", message_id)
        return message_id
