from __future__ import annotations

import logging
from typing import Any

from googleapiclient.discovery import build

from agents.base import trim_str
from agents import cache as agent_cache
from auth.google_auth import get_credentials

log = logging.getLogger(__name__)

_TOOL = "collect_gmail_data"


class GmailAgent:
    def __init__(self, settings, config: dict):
        self._settings = settings

    def collect(self, max_emails: int = 15) -> dict[str, Any]:
        cached = agent_cache.get_cached(_TOOL)
        if cached:
            return cached

        try:
            result = self._fetch(max_emails)
        except Exception as exc:
            log.warning("Gmail collection failed: %s", exc)
            return {"error": str(exc), "has_data": False}

        agent_cache.set_cache(_TOOL, result)
        return result

    def _fetch(self, max_emails: int) -> dict[str, Any]:
        creds = get_credentials()
        service = build("gmail", "v1", credentials=creds)

        result = service.users().messages().list(
            userId="me",
            q="is:unread OR is:important -category:promotions -category:social",
            maxResults=max_emails,
        ).execute()

        message_refs = result.get("messages", [])
        emails: list[dict] = []

        for ref in message_refs:
            try:
                msg = service.users().messages().get(
                    userId="me",
                    id=ref["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                ).execute()
                headers = {h["name"]: h["value"] for h in msg["payload"]["headers"]}
                labels = msg.get("labelIds", [])
                emails.append({
                    "id": ref["id"],
                    "from": trim_str(headers.get("From", ""), 80),
                    "subject": trim_str(headers.get("Subject", "(no subject)"), 120),
                    "date": headers.get("Date", ""),
                    "snippet": trim_str(msg.get("snippet", ""), 150),
                    "is_unread": "UNREAD" in labels,
                    "is_important": "IMPORTANT" in labels,
                    "is_starred": "STARRED" in labels,
                })
            except Exception:
                pass

        unread = [e for e in emails if e["is_unread"]]
        important = [e for e in emails if e["is_important"]]

        return {
            "has_data": bool(emails),
            "emails": emails,
            "total_unread": len(unread),
            "total_important": len(important),
        }
