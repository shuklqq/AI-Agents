from __future__ import annotations

import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import Flow

from auth import token_store

_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


def get_credentials():
    """Return valid Google credentials, refreshing or re-authing as needed."""
    creds = token_store.load()

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_store.save(creds)
        return creds

    # Credentials missing or unrecoverable — need a fresh auth flow
    raise RuntimeError(
        "Google credentials not found or expired. "
        "Run: python main.py auth-google"
    )


def run_auth_flow() -> None:
    """One-time interactive OAuth2 flow. Opens browser, stores refresh token."""
    from config.settings import Settings

    settings = Settings()

    client_config = {
        "installed": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uris": [settings.google_redirect_uri],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }

    flow = Flow.from_client_config(
        client_config,
        scopes=_SCOPES,
        redirect_uri=settings.google_redirect_uri,
    )
    flow.redirect_uri = settings.google_redirect_uri

    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )

    # Start a local HTTP server to catch the OAuth callback
    callback_code: list[str] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            if "code" in params:
                callback_code.append(params["code"][0])
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<h2>Auth complete. You can close this tab.</h2>")

        def log_message(self, *args):
            pass  # suppress access log noise

    port = int(settings.google_redirect_uri.split(":")[-1].split("/")[0])
    server = HTTPServer(("localhost", port), _Handler)
    thread = threading.Thread(target=server.handle_request)
    thread.start()

    print(f"\nOpening browser for Google sign-in...")
    webbrowser.open(auth_url)
    thread.join(timeout=120)

    if not callback_code:
        raise TimeoutError("No OAuth callback received within 120 seconds.")

    flow.fetch_token(code=callback_code[0])
    token_store.save(flow.credentials)
    print("Google credentials saved to auth/tokens/oauth_tokens.json")
