# Required GitHub Secrets

To run the workflow in your own fork, go to:
**Settings → Secrets and variables → Actions → New repository secret**

---

## Anthropic

| Secret | Description | Where to get it |
|--------|-------------|-----------------|
| `ANTHROPIC_API_KEY` | Claude API key | [console.anthropic.com](https://console.anthropic.com/) |
| `CLAUDE_MODEL` | Model ID to use (optional) | Default: `claude-haiku-4-5-20251001` |

---

## Google (Gmail + Calendar)

Google uses OAuth2 — you must complete the one-time browser flow locally first.

**Step 1** — Create OAuth2 credentials:
1. Go to [Google Cloud Console](https://console.cloud.google.com/) → APIs & Services → Credentials
2. Create an **OAuth 2.0 Client ID** (type: Desktop app)
3. Enable **Gmail API** and **Google Calendar API** for your project

**Step 2** — Run the local auth flow:
```bash
cd daily-briefing
python main.py auth-google
```
This writes a token to `daily-briefing/auth/tokens/oauth_tokens.json`.

**Step 3** — Encode the token for GitHub:
```bash
base64 -i daily-briefing/auth/tokens/oauth_tokens.json | tr -d '\n'
```
Copy the output — this is the value for `GOOGLE_OAUTH_TOKEN_B64`.

| Secret | Description |
|--------|-------------|
| `GOOGLE_CLIENT_ID` | OAuth2 client ID from Google Cloud Console |
| `GOOGLE_CLIENT_SECRET` | OAuth2 client secret from Google Cloud Console |
| `GOOGLE_OAUTH_TOKEN_B64` | Base64-encoded contents of `oauth_tokens.json` (from Step 3) |

> **Note:** If the token ever expires, re-run Step 2 locally and update `GOOGLE_OAUTH_TOKEN_B64`.

---

## JIRA

| Secret | Description | Where to get it |
|--------|-------------|-----------------|
| `JIRA_SERVER` | e.g. `https://yourorg.atlassian.net` | Your Atlassian URL |
| `JIRA_EMAIL` | Email you use to log into JIRA | — |
| `JIRA_API_TOKEN` | API token | [id.atlassian.com/manage-profile/security/api-tokens](https://id.atlassian.com/manage-profile/security/api-tokens) |

---

## Slack

| Secret | Description | Where to get it |
|--------|-------------|-----------------|
| `SLACK_BOT_TOKEN` | Bot token starting with `xoxb-` | [api.slack.com/apps](https://api.slack.com/apps) → your app → OAuth & Permissions |
| `SLACK_USER_ID` | Your Slack member ID (e.g. `U0XXXXXXX`) | Slack → Profile → ⋮ → Copy member ID |
| `SLACK_DM_CHANNEL` | Your DM channel ID (e.g. `D0XXXXXXX`) | Open your DM with yourself → copy channel ID from URL |

Required bot scopes: `channels:history`, `groups:history`, `im:history`, `search:read`, `chat:write`, `users:read`

---

## GitHub

| Secret | Description | Where to get it |
|--------|-------------|-----------------|
| `BRIEFING_GITHUB_TOKEN` | Fine-grained PAT | GitHub → Settings → Developer settings → Fine-grained tokens |
| `GITHUB_USERNAME` | Your GitHub username | — |

> Use `BRIEFING_GITHUB_TOKEN` (not `GITHUB_TOKEN` — that name is reserved by GitHub Actions).

Required token permissions: `Contents (read)`, `Pull requests (read)`, `Issues (read)`, `Actions (read)`

---

## PagerDuty (optional)

Leave these unset to disable the PagerDuty section entirely.

| Secret | Description |
|--------|-------------|
| `PAGERDUTY_API_TOKEN` | REST API key from PagerDuty → User settings → API access |
| `PAGERDUTY_USER_EMAIL` | Email associated with your PagerDuty account |

---

## Delivery

| Secret | Description |
|--------|-------------|
| `EMAIL_TO` | Email address to send the brief to |

> `DELIVERY_MODES` is hardcoded to `slack_dm,email` in the workflow to avoid personal data appearing in public Actions logs.
