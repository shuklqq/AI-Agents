"""PII masking layer — strips personal and company-sensitive content before
sending tool results to Claude.

What's KEPT (structural signals Claude needs to reason):
  - Priority, status, type, issue type
  - Relative ages (hours_ago, days_ago, days_until_due, days_idle)
  - Counts and sizes (attendee_count, reply_count, additions, deletions)
  - Boolean flags (is_unread, is_important, is_aged, is_recurring, is_oncall)
  - Severity levels, CI conclusion

What's REMOVED (PII + company-confidential content):
  - Names, email addresses, user handles/logins
  - Message bodies, email subjects/snippets, commit messages
  - Meeting titles, ticket summaries, PR titles, incident titles
  - Repo names (replaced with stable anonymous labels)
  - URLs (contain server hostnames and identifiers)
  - Service names, package names, schedule names
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any


# ── Time helpers ──────────────────────────────────────────────────────────────

def _hours_ago(value: str | float | None) -> int | None:
    """Convert an ISO datetime string or Unix timestamp to hours-ago integer."""
    if value is None:
        return None
    try:
        # Unix timestamp (Slack ts field: "1620000000.123456")
        if isinstance(value, (int, float)) or (
            isinstance(value, str) and re.match(r"^\d+(\.\d+)?$", value)
        ):
            dt = datetime.fromtimestamp(float(value), tz=timezone.utc)
        else:
            # ISO 8601 / RFC variants
            clean = value.replace("Z", "+00:00")
            dt = datetime.fromisoformat(clean)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        return max(0, int(delta.total_seconds() / 3600))
    except Exception:
        return None


def _days_ago(value: str | float | None) -> int | None:
    h = _hours_ago(value)
    return None if h is None else h // 24


def _duration_minutes(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    try:
        s = datetime.fromisoformat(start.replace("Z", "+00:00"))
        e = datetime.fromisoformat(end.replace("Z", "+00:00"))
        return max(0, int((e - s).total_seconds() / 60))
    except Exception:
        return None


def _time_of_day(iso: str | None) -> str | None:
    """Return 'HH:MM' from an ISO datetime — drops date, keeps time."""
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.strftime("%H:%M")
    except Exception:
        return None


# ── Repo label registry (stable within a process lifetime) ────────────────────

_repo_registry: dict[str, str] = {}


def _repo_label(name: str) -> str:
    """Map a repo full_name to a stable anonymous label e.g. [repo-A]."""
    if name not in _repo_registry:
        idx = len(_repo_registry)
        label = f"[repo-{chr(ord('A') + idx % 26)}]"
        _repo_registry[name] = label
    return _repo_registry[name]


# ── Per-agent maskers ─────────────────────────────────────────────────────────

def mask_jira(data: dict[str, Any]) -> dict[str, Any]:
    if not data.get("has_data"):
        return data

    def _clean(issues: list[dict]) -> list[dict]:
        out = []
        for item in issues or []:
            labels = [l.lower() for l in (item.get("labels") or [])]
            out.append({
                "ref":             item.get("key"),
                "priority":        item.get("priority"),
                "status":          item.get("status"),
                "type":            item.get("issue_type"),
                "days_until_due":  item.get("days_until_due"),
                "days_idle":       item.get("days_idle"),
                "is_blocked":      "blocked" in labels,
            })
        return out

    return {
        "has_data":        True,
        "assigned_issues": _clean(data.get("assigned_issues", [])),
        "bugs":            _clean(data.get("bugs", [])),
        "blocked_tickets": _clean(data.get("blocked_tickets", [])),
        "stale_tickets":   _clean(data.get("stale_tickets", [])),
        "total_count":     data.get("total_count", 0),
    }


def mask_gmail(data: dict[str, Any]) -> dict[str, Any]:
    if not data.get("has_data"):
        return data

    emails = []
    for e in data.get("emails", []):
        emails.append({
            "hours_ago":    _hours_ago(e.get("date")),
            "is_unread":    e.get("is_unread"),
            "is_important": e.get("is_important"),
            "is_starred":   e.get("is_starred"),
        })

    return {
        "has_data":        True,
        "emails":          emails,
        "total_unread":    data.get("total_unread", 0),
        "total_important": data.get("total_important", 0),
    }


def mask_calendar(data: dict[str, Any]) -> dict[str, Any]:
    if not data.get("has_data"):
        return data

    def _clean_meeting(m: dict) -> dict:
        attendees = m.get("attendees") or []
        return {
            "start_time":      _time_of_day(m.get("start")),
            "duration_minutes": _duration_minutes(m.get("start"), m.get("end")),
            "attendee_count":  len(attendees),
            "is_recurring":    m.get("is_recurring", False),
            "has_description": bool(m.get("description", "").strip()),
        }

    def _clean_focus(f: dict) -> dict:
        return {
            "start_time":      _time_of_day(f.get("from")),
            "end_time":        _time_of_day(f.get("to")),
            "duration_minutes": f.get("duration_minutes"),
        }

    return {
        "has_data":          True,
        "today_meetings":    [_clean_meeting(m) for m in data.get("today_meetings", [])],
        "upcoming_meetings": [_clean_meeting(m) for m in data.get("upcoming_meetings", [])],
        "focus_time_blocks": [_clean_focus(f) for f in data.get("focus_time_blocks", [])],
        "today_count":       data.get("today_count", 0),
    }


def mask_slack(data: dict[str, Any]) -> dict[str, Any]:
    if not data.get("has_data"):
        return data

    mentions = []
    for m in data.get("mentions_needing_response", []):
        replies = m.get("thread_replies") or []
        mentions.append({
            "hours_ago":   _hours_ago(m.get("ts")),
            "reply_count": len(replies),
        })

    channel_summaries = []
    for c in data.get("channel_summaries", []):
        channel_summaries.append({
            "message_count": c.get("message_count", 0),
        })

    return {
        "has_data":                  True,
        "mentions_needing_response": mentions,
        "channel_summaries":         channel_summaries,
        "total_mentions":            data.get("total_mentions", 0),
    }


def mask_github(data: dict[str, Any]) -> dict[str, Any]:
    if not data.get("has_data"):
        return data

    def _clean_pr(pr: dict) -> dict:
        return {
            "repo":      _repo_label(pr.get("repo", "")),
            "number":    pr.get("number"),
            "age_days":  pr.get("age_days"),
            "is_aged":   pr.get("is_aged", False),
            "draft":     pr.get("draft", False),
            "additions": pr.get("additions"),
            "deletions": pr.get("deletions"),
        }

    def _clean_issue(issue: dict) -> dict:
        return {
            "repo":   _repo_label(issue.get("repo", "")),
            "number": issue.get("number"),
        }

    def _clean_ci(ci: dict) -> dict:
        return {
            "repo":       _repo_label(ci.get("repo", "")),
            "pr_number":  ci.get("pr_number"),
            "conclusion": ci.get("conclusion"),
        }

    def _clean_alert(alert: dict) -> dict:
        return {
            "repo":     _repo_label(alert.get("repo", "")),
            "severity": alert.get("severity"),
        }

    return {
        "has_data":         True,
        "review_requested": [_clean_pr(p) for p in data.get("review_requested", [])],
        "my_open_prs":      [_clean_pr(p) for p in data.get("my_open_prs", [])],
        "assigned_issues":  [_clean_issue(i) for i in data.get("assigned_issues", [])],
        "ci_failures":      [_clean_ci(c) for c in data.get("ci_failures", [])],
        "security_alerts":  [_clean_alert(a) for a in data.get("security_alerts", [])],
        "standup_commits":  len(data.get("standup_prep", [])),
        "aged_pr_count":    data.get("aged_pr_count", 0),
    }


def mask_pagerduty(data: dict[str, Any]) -> dict[str, Any]:
    if not data.get("has_data"):
        return data

    incidents = []
    for inc in data.get("active_incidents", []):
        incidents.append({
            "status":    inc.get("status"),
            "urgency":   inc.get("urgency"),
            "hours_ago": _hours_ago(inc.get("created_at")),
        })

    schedules = []
    for s in data.get("oncall_schedules", []):
        schedules.append({
            "start_time": _time_of_day(s.get("start")),
            "end_time":   _time_of_day(s.get("end")),
        })

    return {
        "has_data":           True,
        "active_incidents":   incidents,
        "incident_count":     data.get("incident_count", 0),
        "oncall_schedules":   schedules,
        "is_currently_oncall": data.get("is_currently_oncall", False),
    }


# ── Dispatch table ────────────────────────────────────────────────────────────

_MASKERS = {
    "collect_jira_data":      mask_jira,
    "collect_gmail_data":     mask_gmail,
    "collect_calendar_data":  mask_calendar,
    "collect_slack_data":     mask_slack,
    "collect_github_data":    mask_github,
    "collect_pagerduty_data": mask_pagerduty,
}


def mask_tool_result(tool_name: str, result: Any) -> Any:
    """Apply the appropriate masker for the given tool, or pass through unchanged."""
    if not isinstance(result, dict):
        return result
    masker = _MASKERS.get(tool_name)
    return masker(result) if masker else result
