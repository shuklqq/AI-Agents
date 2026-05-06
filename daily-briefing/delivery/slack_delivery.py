from __future__ import annotations

import logging

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

log = logging.getLogger(__name__)

# Slack's text limit per message is 40,000 chars; brief is well under that.
# We chunk anyway to stay safe with block kit limits.
_CHUNK_SIZE = 3000


def deliver_via_slack(brief_text: str, settings) -> None:
    if not settings.slack_dm_channel:
        log.warning("SLACK_DM_CHANNEL not set — skipping Slack delivery.")
        return

    client = WebClient(token=settings.slack_bot_token)
    chunks = [
        brief_text[i: i + _CHUNK_SIZE]
        for i in range(0, len(brief_text), _CHUNK_SIZE)
    ]

    try:
        for i, chunk in enumerate(chunks):
            client.chat_postMessage(
                channel=settings.slack_dm_channel,
                text=chunk,
                mrkdwn=True,
            )
        log.info("Briefing delivered via Slack DM (%d chunk(s)).", len(chunks))
    except SlackApiError as exc:
        log.error("Slack delivery failed: %s", exc)
