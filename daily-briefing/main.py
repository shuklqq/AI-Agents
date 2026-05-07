"""Daily Engineering Briefing Agent — CLI entry point.

Commands:
  run-now     Generate the briefing immediately
  auth-google Run the one-time Google OAuth2 browser flow

Scheduling is handled by macOS launchd — see docs/launchd-setup.md
"""
from __future__ import annotations

import argparse
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="briefing",
        description="Personal daily engineering briefing agent.",
    )
    sub = parser.add_subparsers(dest="command", metavar="command")

    sub.add_parser("run-now", help="Generate the briefing immediately and exit.")
    sub.add_parser("auth-google", help="Run the one-time Google OAuth2 browser flow.")

    args = parser.parse_args()

    if args.command == "run-now":
        from scheduler.cron_job import run_briefing
        run_briefing()

    elif args.command == "auth-google":
        from auth.google_auth import run_auth_flow
        run_auth_flow()

    else:
        parser.print_help()
        sys.exit(0)


if __name__ == "__main__":
    main()
