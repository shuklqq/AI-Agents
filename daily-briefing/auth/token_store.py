from __future__ import annotations

import json
from pathlib import Path

from google.oauth2.credentials import Credentials

_TOKENS_DIR = Path(__file__).parent / "tokens"
_TOKENS_FILE = _TOKENS_DIR / "oauth_tokens.json"


def save(creds: Credentials) -> None:
    _TOKENS_DIR.mkdir(exist_ok=True)
    data = {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes or []),
    }
    _TOKENS_FILE.write_text(json.dumps(data, indent=2))


def load() -> Credentials | None:
    if not _TOKENS_FILE.exists():
        return None
    data = json.loads(_TOKENS_FILE.read_text())
    return Credentials(
        token=data["token"],
        refresh_token=data["refresh_token"],
        token_uri=data["token_uri"],
        client_id=data["client_id"],
        client_secret=data["client_secret"],
        scopes=data["scopes"],
    )
