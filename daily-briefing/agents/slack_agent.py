from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from agents.base import trim_str
from agents import cache as agent_cache

log = logging.getLogger(__name__)

_TOOL = "collect_slack_data"


class SlackAgent:
    def __init__(self, settings, config: dict):
        self._client = WebClient(token=settings.slack_bot_token)
        self._user_id = settings.slack_user_id
        self._cfg = config.get("slack", {})

    def collect(self, channels: list[str] | None = None) -> dict[str, Any]:
        cached = agent_cache.get_cached(_TOOL)
        if cached:
            return cached

        try:
            result = self._fetch(channels)
        except Exception as exc:
            log.warning("Slack collection failed: %s", exc)
            return {"error": str(exc), "has_data": False}

        agent_cache.set_cache(_TOOL, result)
        return result

    def _fetch(self, extra_channels: list[str] | None) -> dict[str, Any]:
        channels_to_scan = list(self._cfg.get("channels_to_monitor", []))
        if extra_channels:
            channels_to_scan = list(set(channels_to_scan + extra_channels))

        lookback_hours = self._cfg.get("lookback_hours", 20)
        max_threads = self._cfg.get("max_threads_per_channel", 5)
        oldest_ts = str((datetime.now() - timedelta(hours=lookback_hours)).timestamp())

        mentions: list[dict] = []
        channel_summaries: list[dict] = []

        for channel_id in channels_to_scan:
            try:
                history = self._client.conversations_history(
                    channel=channel_id, oldest=oldest_ts, limit=200
                )
                messages = history.get("messages", [])

                ch_mentions: list[dict] = []
                for msg in messages:
                    if f"<@{self._user_id}>" in msg.get("text", ""):
                        thread_replies = self._fetch_thread_replies(
                            channel_id, msg.get("thread_ts") or msg["ts"]
                        )
                        ch_mentions.append({
                            "channel": channel_id,
                            "ts": msg["ts"],
                            "text": trim_str(msg.get("text", ""), 300),
                            "user": msg.get("user", ""),
                            "thread_replies": thread_replies,
                        })

                mentions.extend(ch_mentions[:max_threads])
                channel_summaries.append({
                    "channel_id": channel_id,
                    "message_count": len(messages),
                    "sample_messages": [
                        trim_str(m.get("text", ""), 150) for m in messages[:8]
                    ],
                })

            except SlackApiError as exc:
                log.warning("Slack channel %s error: %s", channel_id, exc)
                channel_summaries.append({"channel_id": channel_id, "error": str(exc)})

        return {
            "has_data": bool(mentions or channel_summaries),
            "mentions_needing_response": mentions,
            "channel_summaries": channel_summaries,
            "total_mentions": len(mentions),
        }

    def _fetch_thread_replies(self, channel_id: str, thread_ts: str) -> list[dict]:
        try:
            resp = self._client.conversations_replies(
                channel=channel_id, ts=thread_ts, limit=10
            )
            return [
                {"text": trim_str(r.get("text", ""), 200), "user": r.get("user", "")}
                for r in resp.get("messages", [])[1:4]  # skip root, max 3 replies
            ]
        except Exception:
            return []

    def search_threads(self, keywords: list[str], attendees: list[str]) -> list[dict]:
        """Used by meeting_prep: search Slack for threads matching keywords."""
        try:
            query = " ".join(k for k in keywords[:3] if k)
            if not query:
                return []
            result = self._client.search_messages(query=query, count=5)
            matches = result.get("messages", {}).get("matches", [])
            return [
                {
                    "text": trim_str(m.get("text", ""), 250),
                    "channel": m.get("channel", {}).get("name", ""),
                }
                for m in matches
            ]
        except Exception as exc:
            log.warning("Slack search failed: %s", exc)
            return []
