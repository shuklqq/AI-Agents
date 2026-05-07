"""Claude agentic loop orchestrator.

Drives the entire briefing by letting Claude call collector tools,
then synthesizing the final brief in one end_turn pass.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

import anthropic

from config.loader import load_briefing_config
from tools.definitions import TOOL_DEFINITIONS
from tools.masking import mask_tool_result
from agents.jira_agent import JiraAgent
from agents.gmail_agent import GmailAgent
from agents.calendar_agent import CalendarAgent
from agents.slack_agent import SlackAgent
from agents.github_agent import GitHubAgent
from agents.pagerduty_agent import PagerDutyAgent

log = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are a personal engineering briefing assistant. Tool results contain only
structural metadata — names, titles, and message content have been stripped for
privacy. Reason entirely from the structural signals provided (priorities,
statuses, ages, counts, flags, severities).

Your job each morning is to:

1. Call all data-collection tools to gather fresh information.
   Collect JIRA, Gmail, Calendar, Slack, GitHub, and PagerDuty data.
2. After all data is in, synthesize a concise structured morning brief.
3. Identify and highlight cross-cutting concerns:
   - Deadline clustering: if 3+ tickets have days_until_due within a 5-day window, flag a "deadline crunch"
   - PR aging: PRs where is_aged=true need urgent callout
   - Blocked tickets: surface any tickets where is_blocked=true
   - On-call: if is_currently_oncall=true, lead with active incidents
   - Overload signal: flag if today_count > 4 meetings or total_count > 15 tickets
4. Do NOT call get_meeting_prep_brief — it requires content data that is unavailable.
5. If a section has no items, OMIT it entirely. Do not write "No items found."
6. Keep each section tight — bullet points only, no prose paragraphs.
7. Use ref IDs (e.g. ENG-123) and anonymous labels (e.g. [repo-A]) as-is from the data.

Today is {today}.
"""

_BRIEF_FORMAT = """\
Format the final briefing exactly as follows (omit sections with no data):

## Morning Briefing — {today}

### 🚨 Urgent / On-Call
(Active PagerDuty incidents, P0/P1 alerts — only if present)

### 📋 JIRA — Action Required
Grouped: Critical/High first, then Medium.
Sub-sections: Bugs | Blocked | Approaching Deadlines | Stale (idle >14 days)

### 📧 Email — Needs Attention
Only emails that require a response or action. Skip FYIs.

### 📅 Today's Meetings
Each meeting: time, attendees (first names), one-line topic if clear.
After meetings list: best focus window(s) today.

### 💬 Slack — Awaiting Your Input
Threads where you're @mentioned, ordered by recency. Include channel name.

### 🔁 GitHub — Code Review Queue
PRs needing your review, sorted oldest-first. Flag aged PRs with ⚠️.
Sub-sections: My Open PRs | Assigned Issues | CI Failures | Security Alerts

### 📊 Yesterday / Standup Prep
Brief list of commits and merged PRs from the last 24 hours.

### ⚠️ Cross-Cutting Alerts
Deadline crunch warnings, PR aging summary, sprint burndown if relevant.

### 📌 Meeting Prep
For each meeting today: 2-3 related JIRA tickets + recent Slack threads.
"""


class BriefingOrchestrator:
    def __init__(self, settings):
        self._settings = settings
        self._config = load_briefing_config()
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

        self._agents: dict[str, Any] = {
            "collect_jira_data": JiraAgent(settings, self._config),
            "collect_gmail_data": GmailAgent(settings, self._config),
            "collect_calendar_data": CalendarAgent(settings, self._config),
            "collect_slack_data": SlackAgent(settings, self._config),
            "collect_github_data": GitHubAgent(settings, self._config),
            "collect_pagerduty_data": PagerDutyAgent(settings, self._config),
        }

    def run(self) -> str:
        """Execute the full agentic loop. Returns the final brief as a string."""
        today = datetime.now().strftime("%A, %B %d, %Y")
        system_text = _SYSTEM_PROMPT.format(today=today)
        user_message = (
            f"Please generate my morning briefing for {today}. "
            "Collect data from all available sources and produce the structured brief.\n\n"
            + _BRIEF_FORMAT.format(today=today)
        )

        messages: list[dict] = [{"role": "user", "content": user_message}]

        while True:
            response = self._client.messages.create(
                model=self._settings.claude_model,
                max_tokens=2500,
                system=[
                    {
                        "type": "text",
                        "text": system_text,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                tools=TOOL_DEFINITIONS,
                messages=messages,
            )

            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                return next(
                    (b.text for b in response.content if b.type == "text"), ""
                )

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    result = self._dispatch(block.name, block.input)
                    masked = mask_tool_result(block.name, result)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": self._cap(masked),
                    })
                messages.append({"role": "user", "content": tool_results})
                continue

            raise RuntimeError(f"Unexpected stop_reason: {response.stop_reason}")

    # ── Tool dispatch ──────────────────────────────────────────────────────────

    def _dispatch(self, name: str, tool_input: dict) -> Any:
        try:
            if name == "get_meeting_prep_brief":
                return self._meeting_prep(**tool_input)

            agent = self._agents.get(name)
            if agent is None:
                return {"error": f"Unknown tool: {name}"}

            # All agents expose collect(**kwargs)
            collect = getattr(agent, "collect", None)
            if collect is None:
                return {"error": f"Agent for {name} has no collect() method"}

            return collect(**tool_input)

        except Exception as exc:
            log.warning("Tool %s failed: %s", name, exc)
            return {"error": f"{type(exc).__name__}: {exc}", "has_data": False}

    def _meeting_prep(
        self,
        meeting_title: str,
        meeting_time: str = "",
        attendees: list[str] | None = None,
    ) -> dict:
        jira_context = self._agents["collect_jira_data"].search_by_keywords(
            keywords=meeting_title.split()[:6]
        )
        slack_context = self._agents["collect_slack_data"].search_threads(
            keywords=meeting_title.split()[:4],
            attendees=attendees or [],
        )
        return {
            "meeting_title": meeting_title,
            "meeting_time": meeting_time,
            "related_jira_tickets": jira_context,
            "related_slack_threads": slack_context,
        }

    @staticmethod
    def _cap(result: Any, max_chars: int = 6000) -> str:
        """Serialize and hard-cap tool result size to limit input tokens."""
        serialized = json.dumps(result, default=str)
        if len(serialized) <= max_chars:
            return serialized
        return json.dumps({
            "truncated": True,
            "data": serialized[:max_chars],
            "original_chars": len(serialized),
        })
