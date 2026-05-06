from __future__ import annotations

from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Anthropic
    anthropic_api_key: str
    claude_model: str = "claude-haiku-4-5-20251001"

    # JIRA
    jira_server: str = ""
    jira_email: str = ""
    jira_api_token: str = ""

    # Google OAuth2
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8080/callback"

    # Slack
    slack_bot_token: str = ""
    slack_user_id: str = ""

    # GitHub
    github_token: str = ""
    github_username: str = ""

    # PagerDuty (optional — leave blank to disable)
    pagerduty_api_token: Optional[str] = None
    pagerduty_user_email: Optional[str] = None

    # Delivery
    delivery_modes: str = "terminal"
    slack_dm_channel: Optional[str] = None
    email_to: Optional[str] = None

    @property
    def delivery_mode_list(self) -> list[str]:
        return [m.strip() for m in self.delivery_modes.split(",") if m.strip()]
