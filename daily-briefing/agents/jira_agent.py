from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from jira import JIRA

from agents.base import trim_str
from agents import cache as agent_cache

log = logging.getLogger(__name__)

_TOOL = "collect_jira_data"


class JiraAgent:
    def __init__(self, settings, config: dict):
        self._settings = settings
        self._cfg = config.get("jira", {})
        self._features = config.get("features", {})
        self._analysis = config.get("analysis", {})
        self._jira: JIRA | None = None

    def _client(self) -> JIRA:
        if self._jira is None:
            self._jira = JIRA(
                server=self._settings.jira_server,
                basic_auth=(self._settings.jira_email, self._settings.jira_api_token),
            )
        return self._jira

    def collect(self, include_blocked_analysis: bool = True) -> dict[str, Any]:
        cached = agent_cache.get_cached(_TOOL)
        if cached:
            return cached

        try:
            result = self._fetch(include_blocked_analysis)
        except Exception as exc:
            log.warning("JIRA collection failed: %s", exc)
            return {"error": str(exc), "has_data": False}

        agent_cache.set_cache(_TOOL, result)
        return result

    def _fetch(self, include_blocked_analysis: bool) -> dict[str, Any]:
        jira = self._client()
        project_keys = self._cfg.get("project_keys", [])
        max_issues = self._cfg.get("max_issues", 25)
        blocked_label = self._cfg.get("blocked_label", "blocked")
        stale_days = self._cfg.get("stale_days", 14)

        project_filter = (
            "(" + " OR ".join(f'project = "{k}"' for k in project_keys) + ")"
            if project_keys
            else ""
        )
        jql = (
            f"assignee = currentUser() AND statusCategory != Done"
            + (f" AND {project_filter}" if project_filter else "")
            + " ORDER BY priority ASC, duedate ASC"
        )
        issues = jira.search_issues(
            jql,
            maxResults=max_issues,
            fields="summary,priority,status,duedate,labels,issuetype,updated,assignee",
        )

        now = datetime.now().date()
        assigned: list[dict] = []
        bugs: list[dict] = []
        blocked: list[dict] = []
        stale: list[dict] = []

        for issue in issues:
            f = issue.fields
            due = str(f.duedate) if f.duedate else None
            days_until_due = None
            if due:
                days_until_due = (datetime.strptime(due, "%Y-%m-%d").date() - now).days

            last_updated = datetime.fromisoformat(
                str(f.updated).replace("Z", "+00:00")
            ).date() if f.updated else None
            days_idle = (now - last_updated).days if last_updated else None

            item: dict = {
                "key": issue.key,
                "summary": trim_str(f.summary, 100),
                "priority": f.priority.name if f.priority else "None",
                "status": f.status.name,
                "issue_type": f.issuetype.name,
                "due_date": due,
                "days_until_due": days_until_due,
                "days_idle": days_idle,
                "labels": list(f.labels or []),
                "url": f"{self._settings.jira_server}/browse/{issue.key}",
            }
            assigned.append(item)

            if f.issuetype.name.lower() == "bug":
                bugs.append(item)

            if blocked_label in (f.labels or []):
                blocked.append(item)

            stale_threshold = self._features.get("stale_tickets", {}).get(
                "enabled", True
            )
            if stale_threshold and days_idle and days_idle >= stale_days:
                stale.append(item)

        return {
            "has_data": bool(assigned),
            "assigned_issues": assigned,
            "bugs": bugs,
            "blocked_tickets": blocked,
            "stale_tickets": stale,
            "total_count": len(assigned),
        }

    def search_by_keywords(self, keywords: list[str]) -> list[dict]:
        """Used by meeting_prep: find tickets matching keywords."""
        try:
            jira = self._client()
            kw_query = " OR ".join(f'summary ~ "{k}"' for k in keywords[:5] if k)
            if not kw_query:
                return []
            issues = jira.search_issues(
                f"({kw_query}) AND statusCategory != Done ORDER BY updated DESC",
                maxResults=8,
                fields="summary,priority,status,assignee",
            )
            return [
                {
                    "key": i.key,
                    "summary": trim_str(i.fields.summary, 100),
                    "status": i.fields.status.name,
                    "assignee": getattr(i.fields.assignee, "displayName", "Unassigned"),
                    "url": f"{self._settings.jira_server}/browse/{i.key}",
                }
                for i in issues
            ]
        except Exception as exc:
            log.warning("JIRA keyword search failed: %s", exc)
            return []
