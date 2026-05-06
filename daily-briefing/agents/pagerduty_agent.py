from __future__ import annotations

import logging
from typing import Any

import httpx

from agents.base import trim_str
from agents import cache as agent_cache

log = logging.getLogger(__name__)

_TOOL = "collect_pagerduty_data"
_BASE = "https://api.pagerduty.com"


class PagerDutyAgent:
    def __init__(self, settings, config: dict):
        self._token = settings.pagerduty_api_token
        self._user_email = settings.pagerduty_user_email

    def collect(self) -> dict[str, Any] | None:
        if not self._token:
            return None  # PagerDuty not configured — omit section

        cached = agent_cache.get_cached(_TOOL)
        if cached:
            return cached

        try:
            result = self._fetch()
        except Exception as exc:
            log.warning("PagerDuty collection failed: %s", exc)
            return {"error": str(exc), "has_data": False}

        agent_cache.set_cache(_TOOL, result)
        return result

    def _fetch(self) -> dict[str, Any]:
        headers = {
            "Authorization": f"Token token={self._token}",
            "Accept": "application/vnd.pagerduty+json;version=2",
            "From": self._user_email or "",
        }

        with httpx.Client(headers=headers, timeout=15) as client:
            me_resp = client.get(f"{_BASE}/users/me")
            me_resp.raise_for_status()
            user_id = me_resp.json()["user"]["id"]

            inc_resp = client.get(
                f"{_BASE}/incidents",
                params={
                    "user_ids[]": user_id,
                    "statuses[]": ["triggered", "acknowledged"],
                    "limit": 10,
                },
            )
            inc_resp.raise_for_status()

            oncall_resp = client.get(
                f"{_BASE}/oncalls",
                params={"user_ids[]": user_id, "limit": 5},
            )
            oncall_resp.raise_for_status()

        incidents = [
            {
                "id": inc["id"],
                "title": trim_str(inc["title"], 100),
                "status": inc["status"],
                "urgency": inc["urgency"],
                "created_at": inc["created_at"],
                "service": inc.get("service", {}).get("summary", ""),
                "description": trim_str(
                    inc.get("body", {}).get("details", ""), 150
                ),
                "url": inc["html_url"],
            }
            for inc in inc_resp.json().get("incidents", [])
        ]

        oncall = [
            {
                "schedule": oc.get("schedule", {}).get("summary", "Override"),
                "start": oc["start"],
                "end": oc["end"],
            }
            for oc in oncall_resp.json().get("oncalls", [])
        ]

        return {
            "has_data": bool(incidents or oncall),
            "active_incidents": incidents,
            "incident_count": len(incidents),
            "oncall_schedules": oncall,
            "is_currently_oncall": bool(oncall),
        }
