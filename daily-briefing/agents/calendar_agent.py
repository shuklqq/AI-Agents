from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta
from typing import Any

from googleapiclient.discovery import build

from agents.base import trim_str
from agents import cache as agent_cache
from auth.google_auth import get_credentials

log = logging.getLogger(__name__)

_TOOL = "collect_calendar_data"


class CalendarAgent:
    def __init__(self, settings, config: dict):
        self._cfg = config.get("calendar", {})
        self._analysis = config.get("analysis", {})

    def collect(self) -> dict[str, Any]:
        cached = agent_cache.get_cached(_TOOL)
        if cached:
            return cached

        try:
            result = self._fetch()
        except Exception as exc:
            log.warning("Calendar collection failed: %s", exc)
            return {"error": str(exc), "has_data": False}

        agent_cache.set_cache(_TOOL, result)
        return result

    def _fetch(self) -> dict[str, Any]:
        creds = get_credentials()
        service = build("calendar", "v3", credentials=creds)

        now = datetime.now(timezone.utc)
        days_ahead = self._cfg.get("days_ahead", 3)
        end = now + timedelta(days=days_ahead)
        cal_ids = self._cfg.get("calendar_ids", ["primary"])

        raw_events: list[dict] = []
        for cal_id in cal_ids:
            try:
                resp = service.events().list(
                    calendarId=cal_id,
                    timeMin=now.isoformat(),
                    timeMax=end.isoformat(),
                    singleEvents=True,
                    orderBy="startTime",
                    maxResults=50,
                ).execute()
                raw_events.extend(resp.get("items", []))
            except Exception as exc:
                log.warning("Could not fetch calendar %s: %s", cal_id, exc)

        meetings: list[dict] = []
        for event in sorted(
            raw_events, key=lambda e: e.get("start", {}).get("dateTime", "")
        ):
            start_dt = event.get("start", {}).get("dateTime")
            if not start_dt:
                continue  # skip all-day events
            end_dt = event.get("end", {}).get("dateTime", "")
            attendees = [
                {"name": a.get("displayName", ""), "email": a.get("email", "")}
                for a in event.get("attendees", [])
                if not a.get("resource", False)
            ]
            meetings.append({
                "id": event["id"],
                "title": trim_str(event.get("summary", "(No title)"), 80),
                "start": start_dt,
                "end": end_dt,
                "attendees": attendees[:10],
                "description": trim_str(event.get("description", ""), 200),
                "location": trim_str(event.get("location", ""), 100),
                "meeting_link": event.get("hangoutLink") or event.get("location", ""),
                "organizer": event.get("organizer", {}).get("email", ""),
                "is_recurring": bool(event.get("recurringEventId")),
            })

        today_str = now.date().isoformat()
        today_meetings = [m for m in meetings if m["start"].startswith(today_str)]
        upcoming = [m for m in meetings if not m["start"].startswith(today_str)]

        focus_blocks = self._compute_focus_blocks(today_meetings, now)

        return {
            "has_data": bool(meetings),
            "today_meetings": today_meetings,
            "upcoming_meetings": upcoming,
            "focus_time_blocks": focus_blocks,
            "today_count": len(today_meetings),
        }

    def _compute_focus_blocks(
        self, today_meetings: list[dict], now: datetime
    ) -> list[dict]:
        """Return free blocks of >= min_minutes between today's meetings."""
        min_mins = self._analysis.get("focus_block_min_minutes", 60)
        work_start = now.replace(hour=9, minute=0, second=0, microsecond=0)
        work_end = now.replace(hour=18, minute=0, second=0, microsecond=0)

        busy: list[tuple[datetime, datetime]] = []
        for m in today_meetings:
            try:
                s = datetime.fromisoformat(m["start"]).astimezone(timezone.utc)
                e = datetime.fromisoformat(m["end"]).astimezone(timezone.utc)
                busy.append((s, e))
            except Exception:
                pass
        busy.sort()

        blocks: list[dict] = []
        cursor = max(work_start.astimezone(timezone.utc), now)
        for bstart, bend in busy:
            if bstart > cursor:
                duration = int((bstart - cursor).total_seconds() / 60)
                if duration >= min_mins:
                    blocks.append({
                        "from": cursor.isoformat(),
                        "to": bstart.isoformat(),
                        "duration_minutes": duration,
                    })
            cursor = max(cursor, bend)

        end_utc = work_end.astimezone(timezone.utc)
        if end_utc > cursor:
            duration = int((end_utc - cursor).total_seconds() / 60)
            if duration >= min_mins:
                blocks.append({
                    "from": cursor.isoformat(),
                    "to": end_utc.isoformat(),
                    "duration_minutes": duration,
                })
        return blocks
