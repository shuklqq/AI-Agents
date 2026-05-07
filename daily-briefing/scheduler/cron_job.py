from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def run_briefing() -> None:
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
