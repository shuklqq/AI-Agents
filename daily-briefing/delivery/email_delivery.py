from __future__ import annotations

import base64
import logging
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from googleapiclient.discovery import build

from auth.google_auth import get_credentials

log = logging.getLogger(__name__)


def deliver_via_email(brief_text: str, settings) -> None:
    if not settings.email_to:
        log.warning("EMAIL_TO not set — skipping email delivery.")
        return

    try:
        creds = get_credentials()
        service = build("gmail", "v1", credentials=creds)

        subject = f"Morning Briefing — {datetime.now().strftime('%A, %B %d, %Y')}"

        # Build a simple HTML version from the markdown
        html_body = _md_to_html(brief_text)

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = "me"
        msg["To"] = settings.email_to
        msg.attach(MIMEText(brief_text, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        service.users().messages().send(
            userId="me", body={"raw": raw}
        ).execute()

        log.info("Briefing delivered via email to %s.", settings.email_to)
    except Exception as exc:
        log.error("Email delivery failed: %s", exc)


def _md_to_html(text: str) -> str:
    """Minimal markdown → HTML for the email body."""
    lines = []
    for line in text.splitlines():
        if line.startswith("## "):
            lines.append(f"<h2>{line[3:]}</h2>")
        elif line.startswith("### "):
            lines.append(f"<h3>{line[4:]}</h3>")
        elif line.startswith("- ") or line.startswith("* "):
            lines.append(f"<li>{line[2:]}</li>")
        elif line.strip() == "":
            lines.append("<br>")
        else:
            lines.append(f"<p>{line}</p>")
    body = "\n".join(lines)
    return (
        "<html><body style='font-family:sans-serif;max-width:800px;margin:auto'>"
        + body
        + "</body></html>"
    )
