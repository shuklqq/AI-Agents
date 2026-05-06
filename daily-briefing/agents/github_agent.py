from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta
from typing import Any

from github import Github, Auth
from github.GithubException import GithubException

from agents.base import trim_str
from agents import cache as agent_cache

log = logging.getLogger(__name__)

_TOOL = "collect_github_data"


class GitHubAgent:
    def __init__(self, settings, config: dict):
        self._auth = Auth.Token(settings.github_token)
        self._username = settings.github_username
        self._cfg = config.get("github", {})
        self._features = config.get("features", {})

    def collect(self, repos: list[str] | None = None) -> dict[str, Any]:
        cached = agent_cache.get_cached(_TOOL)
        if cached:
            return cached

        try:
            result = self._fetch(repos)
        except Exception as exc:
            log.warning("GitHub collection failed: %s", exc)
            return {"error": str(exc), "has_data": False}

        agent_cache.set_cache(_TOOL, result)
        return result

    def _fetch(self, override_repos: list[str] | None) -> dict[str, Any]:
        gh = Github(auth=self._auth)
        repos_to_check = override_repos or self._cfg.get("repos", [])
        aging_days = self._cfg.get("pr_aging_days", 2)
        max_prs = self._cfg.get("max_prs_per_repo", 10)
        now = datetime.now(timezone.utc)
        aging_threshold = now - timedelta(days=aging_days)

        review_requested: list[dict] = []
        my_open_prs: list[dict] = []
        assigned_issues: list[dict] = []
        ci_failures: list[dict] = []
        security_alerts: list[dict] = []
        team_activity: list[dict] = []

        for repo_name in repos_to_check:
            try:
                repo = gh.get_repo(repo_name)
                self._collect_prs(
                    repo, now, aging_threshold, max_prs,
                    review_requested, my_open_prs, ci_failures, team_activity
                )
                self._collect_issues(repo, assigned_issues)

                if self._features.get("dependabot_alerts", {}).get("enabled", True):
                    self._collect_security_alerts(repo, security_alerts)

            except GithubException as exc:
                log.warning("GitHub repo %s error: %s", repo_name, exc)

        aged_prs = [pr for pr in review_requested if pr.get("is_aged")]
        review_requested.sort(key=lambda p: p.get("age_days", 0), reverse=True)

        # Standup prep: yesterday's commits/merges
        standup_items: list[dict] = []
        if self._features.get("standup_prep", {}).get("enabled", True):
            standup_items = self._collect_standup(gh, repos_to_check, now)

        return {
            "has_data": bool(
                review_requested or my_open_prs or assigned_issues
                or ci_failures or security_alerts
            ),
            "review_requested": review_requested[:20],
            "my_open_prs": my_open_prs[:10],
            "assigned_issues": assigned_issues[:15],
            "ci_failures": ci_failures[:10],
            "security_alerts": security_alerts[:10],
            "team_activity": team_activity[:10],
            "standup_prep": standup_items[:8],
            "aged_pr_count": len(aged_prs),
        }

    def _collect_prs(
        self, repo, now, aging_threshold, max_prs,
        review_requested, my_open_prs, ci_failures, team_activity
    ):
        for pr in list(repo.get_pulls(state="open"))[:max_prs * 2]:
            age_days = (now - pr.created_at.replace(tzinfo=timezone.utc)).days

            # Review requested from me
            reviewers = [r.login for r in pr.requested_reviewers]
            if self._username in reviewers:
                is_aged = pr.created_at.replace(tzinfo=timezone.utc) < aging_threshold
                review_requested.append({
                    "repo": repo.full_name,
                    "number": pr.number,
                    "title": trim_str(pr.title, 100),
                    "author": pr.user.login,
                    "age_days": age_days,
                    "is_aged": is_aged,
                    "url": pr.html_url,
                    "draft": pr.draft,
                    "additions": pr.additions,
                    "deletions": pr.deletions,
                })

                # Check CI status on my review-requested PRs
                if self._features.get("ci_build_failures", {}).get("enabled", True):
                    self._check_ci(repo, pr, ci_failures)

            # My own open PRs
            if pr.user.login == self._username:
                my_open_prs.append({
                    "repo": repo.full_name,
                    "number": pr.number,
                    "title": trim_str(pr.title, 100),
                    "age_days": age_days,
                    "url": pr.html_url,
                    "draft": pr.draft,
                })

            # Team activity (not me, recent)
            if (
                self._features.get("team_pr_activity", {}).get("enabled", True)
                and pr.user.login != self._username
                and age_days <= 1
            ):
                team_activity.append({
                    "repo": repo.full_name,
                    "number": pr.number,
                    "title": trim_str(pr.title, 80),
                    "author": pr.user.login,
                    "url": pr.html_url,
                })

    def _collect_issues(self, repo, assigned_issues: list[dict]):
        for issue in repo.get_issues(state="open", assignee=self._username):
            if issue.pull_request is None:
                assigned_issues.append({
                    "repo": repo.full_name,
                    "number": issue.number,
                    "title": trim_str(issue.title, 100),
                    "labels": [l.name for l in issue.labels],
                    "url": issue.html_url,
                })

    def _check_ci(self, repo, pr, ci_failures: list[dict]):
        try:
            commit = repo.get_commit(pr.head.sha)
            for check_run in commit.get_check_runs():
                if check_run.conclusion in ("failure", "timed_out"):
                    ci_failures.append({
                        "repo": repo.full_name,
                        "pr_number": pr.number,
                        "pr_title": trim_str(pr.title, 80),
                        "check_name": check_run.name,
                        "conclusion": check_run.conclusion,
                        "url": check_run.html_url,
                    })
        except Exception:
            pass

    def _collect_security_alerts(self, repo, security_alerts: list[dict]):
        try:
            for alert in repo.get_vulnerability_alert():
                security_alerts.append({
                    "repo": repo.full_name,
                    "package": getattr(alert, "affected_package_name", "unknown"),
                    "severity": getattr(alert, "severity", "unknown"),
                    "url": repo.html_url + "/security/dependabot",
                })
        except Exception:
            pass  # API may not support this for all repos/auth levels

    def _collect_standup(
        self, gh: Github, repos: list[str], now: datetime
    ) -> list[dict]:
        yesterday_start = (now - timedelta(hours=24)).isoformat()
        items: list[dict] = []
        try:
            for repo_name in repos:
                repo = gh.get_repo(repo_name)
                for commit in repo.get_commits(author=self._username, since=now - timedelta(hours=24)):
                    items.append({
                        "repo": repo_name,
                        "type": "commit",
                        "message": trim_str(commit.commit.message.split("\n")[0], 80),
                        "url": commit.html_url,
                    })
        except Exception as exc:
            log.debug("Standup commit fetch failed: %s", exc)
        return items
