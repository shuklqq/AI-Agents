"""Claude tool definitions for the briefing orchestrator.

Each entry maps directly to a collector subagent's collect() method.
The last tool in the list carries cache_control so Anthropic caches the
entire tool array prefix (stable across all daily runs).
"""
from __future__ import annotations

TOOL_DEFINITIONS: list[dict] = [
    {
        "name": "collect_jira_data",
        "description": (
            "Fetch JIRA issues assigned to the user: tasks, bugs, and epics with "
            "their priority, status, and due dates. Also returns tickets the user "
            "is blocking or is blocked by, and stale tickets with no recent activity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "include_blocked_analysis": {
                    "type": "boolean",
                    "description": "Include blocking/blocked-by analysis.",
                    "default": True,
                }
            },
            "required": [],
        },
    },
    {
        "name": "collect_gmail_data",
        "description": (
            "Fetch priority Gmail messages: unread and important emails needing "
            "attention or action. Returns per-email metadata with subject, sender, "
            "date, and a short snippet. Excludes promotional and social categories."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "max_emails": {
                    "type": "integer",
                    "description": "Maximum number of emails to return.",
                    "default": 15,
                }
            },
            "required": [],
        },
    },
    {
        "name": "collect_calendar_data",
        "description": (
            "Fetch Google Calendar events for today and the next few days. "
            "Returns meeting title, time, attendees, and description. "
            "Also computes free focus-time blocks of at least 60 minutes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "collect_slack_data",
        "description": (
            "Fetch Slack activity: threads where the user is @mentioned and "
            "needs to respond, plus summaries of monitored public channels. "
            "Returns threads sorted by recency."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "channels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Extra channel IDs to scan beyond the configured defaults.",
                }
            },
            "required": [],
        },
    },
    {
        "name": "collect_github_data",
        "description": (
            "Fetch GitHub activity: PRs where review is requested from the user "
            "(sorted by age, aged PRs flagged), the user's own open PRs with review "
            "status, assigned issues, CI build failures on open PRs, Dependabot "
            "security alerts, and teammates' recent PR activity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "repos": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Override repos to check (defaults to config).",
                }
            },
            "required": [],
        },
    },
    {
        "name": "collect_pagerduty_data",
        "description": (
            "Fetch PagerDuty data: active incidents assigned to or escalated to "
            "the user, current on-call schedule windows. Returns null when "
            "PagerDuty is not configured."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_meeting_prep_brief",
        "description": (
            "For a specific calendar meeting, pull related JIRA tickets and recent "
            "Slack threads to help the user arrive prepared. Uses keyword matching "
            "on the meeting title and attendees."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "meeting_title": {
                    "type": "string",
                    "description": "Title or subject of the meeting.",
                },
                "meeting_time": {
                    "type": "string",
                    "description": "ISO 8601 start time of the meeting.",
                },
                "attendees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Attendee names or email addresses.",
                },
            },
            "required": ["meeting_title"],
        },
        # Stable last tool — cache control point for the entire tool array prefix
        "cache_control": {"type": "ephemeral"},
    },
]
