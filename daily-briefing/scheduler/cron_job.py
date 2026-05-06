from __future__ import annotations

import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

log = logging.getLogger(__name__)


def run_briefing() -> None:
    """Entry point called by APScheduler at 8 AM and by `run-now`."""
    from config.settings import Settings
    from agents.orchestrator import BriefingOrchestrator
    from delivery.rich_renderer import render_briefing
    from delivery.slack_delivery import deliver_via_slack
    from delivery.email_delivery import deliver_via_email

    settings = Settings()
    orchestrator = BriefingOrchestrator(settings)

    log.info("Generating morning briefing…")
    brief = orchestrator.run()
    log.info("Briefing generated (%d chars).", len(brief))

    modes = settings.delivery_mode_list

    if "terminal" in modes:
        render_briefing(brief)

    if "slack_dm" in modes:
        deliver_via_slack(brief, settings)

    if "email" in modes:
        deliver_via_email(brief, settings)


def start_scheduler(hour: int = 8, minute: int = 0) -> None:
    """Start the blocking APScheduler. Runs until the process is killed."""
    scheduler = BlockingScheduler()
    scheduler.add_job(
        run_briefing,
        trigger=CronTrigger(hour=hour, minute=minute),
        id="morning_briefing",
        name="Morning Engineering Briefing",
        misfire_grace_time=300,  # allow up to 5-min delay before skipping
        coalesce=True,
    )
    log.info("Scheduler started — next briefing at %02d:%02d daily.", hour, minute)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped.")
