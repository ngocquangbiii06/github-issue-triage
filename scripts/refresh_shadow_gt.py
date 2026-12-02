"""Refresh human ground truth for shadow predictions. GitHub is only read, with GET requests.

Run from the repo root: uv run python scripts/refresh_shadow_gt.py [--repo owner/name] [--limit 50]
The token is optional (GITHUB_TOKEN, then `gh auth token`); without one GitHub allows 60 requests/hour.
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import shadow_store  # noqa: E402
from build_dataset import actor_is_bot, last_label_actors, type_of  # noqa: E402
from predictor_api import GitHubEvent, GitHubIssue, _initial_nonbot_type, _labeled_events  # noqa: E402
from taxonomy import group_of  # noqa: E402

API = "https://api.github.com"
TIMEOUT = 30
logger = logging.getLogger("refresh_shadow_gt")


class RateLimited(Exception):
    """GitHub refused further reads (HTTP 403 or 429)."""


def resolve_token() -> str | None:
    """Return a token if one is available. Callers must never print or log it."""
    token = os.getenv("GITHUB_TOKEN")
    if token:
        return token
    try:
        result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=False)
    except OSError:  # gh is not installed
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _is_github_api_url(url: str) -> bool:
    """Allow only HTTPS requests to api.github.com so pagination never leaks credentials off-origin."""
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.netloc.lower() == "api.github.com"


def _repo_from_url(url: str | None) -> str | None:
    """Extract lowercase 'owner/repo' from a github.com or api.github.com repository URL."""
    if not url or not isinstance(url, str):
        return None
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.path.startswith("/"):
        return None
    host = parts.netloc.lower()
    segments = parts.path[1:].rstrip("/").split("/")
    if host == "github.com":
        if len(segments) >= 2 and segments[0] and segments[1]:
            return f"{segments[0]}/{segments[1]}".lower()
        return None
    if host == "api.github.com":
        if len(segments) >= 3 and segments[0].lower() == "repos" and segments[1] and segments[2]:
            return f"{segments[1]}/{segments[2]}".lower()
        return None
    return None


def _get(session: requests.Session, url: str) -> requests.Response | None:
    """GET one page. Return None when the resource no longer exists."""
    if not _is_github_api_url(url):
        raise ValueError(f"Refusing off-origin GitHub API URL: {url}")
    response = session.get(url, timeout=TIMEOUT)
    if response.status_code in (403, 429):
        raise RateLimited(f"HTTP {response.status_code}")
    if response.status_code in (404, 410):  # 410: the issue was deleted
        return None
    response.raise_for_status()
    return response


def fetch_issue(session: requests.Session, repo: str, number: int) -> tuple[GitHubIssue, str | None] | None:
    response = _get(session, f"{API}/repos/{repo}/issues/{number}")
    if response is None:
        return None
    raw = response.json()
    issue = GitHubIssue.model_validate(raw)
    canonical_repo = _repo_from_url(raw.get("repository_url")) or _repo_from_url(issue.html_url)
    return issue, canonical_repo


def fetch_events(session: requests.Session, repo: str, number: int) -> list[GitHubEvent] | None:
    url = f"{API}/repos/{repo}/issues/{number}/events?per_page=100"
    events = []
    while url:
        response = _get(session, url)
        if response is None:
            return None
        events.extend(GitHubEvent.model_validate(event) for event in response.json())
        url = response.links.get("next", {}).get("url")
    return events


def save_ground_truth(issue: GitHubIssue, raw_events: list[GitHubEvent]) -> None:
    """Keep only human labels, following the same rules as POST /shadow/ground_truth."""
    events = _labeled_events(raw_events)
    actors = last_label_actors(events)
    nonbot_labels = [label for label in issue.label_names if not actor_is_bot(actors.get(label))]
    features = [label for label in nonbot_labels if label.startswith("feature:")]
    type_label = type_of(nonbot_labels)
    template_label = _initial_nonbot_type(issue.created_at, events)
    shadow_store.upsert_ground_truth(
        issue.number, human_feature_labels=features, component=group_of(features),
        type_label=type_label, template_label=template_label, state=issue.state,
        misfiled=template_label != type_label if template_label and type_label else None,
    )


def refresh(
    session: requests.Session,
    repo: str,
    issue_numbers: list[int],
    stored_urls: dict[int, list[str]] | None = None,
) -> int:
    """Update ground truth issue by issue, so progress survives a rate limit. Return the count."""
    expected_repo = repo.strip().strip("/").lower()
    refreshed = 0
    for number in issue_numbers:
        urls = (stored_urls or {}).get(number, [])
        stored_repos = {r for u in urls if (r := _repo_from_url(u)) is not None}
        if stored_repos and stored_repos != {expected_repo}:
            logger.warning(
                "Skipping #%s: stored prediction repo %s does not match requested %s",
                number, sorted(stored_repos), expected_repo,
            )
            continue
        try:
            fetched = fetch_issue(session, repo, number)
            if fetched is None:
                logger.warning("Skipping #%s: not found in %s", number, repo)
                continue
            issue, returned_repo = fetched
            # A transferred issue redirects to a different number or repository.
            if issue.number != number:
                logger.warning("Skipping #%s: returned issue #%s does not match", number, issue.number)
                continue
            if returned_repo is not None and returned_repo != expected_repo:
                logger.warning(
                    "Skipping #%s: returned repository %s does not match %s",
                    number, returned_repo, expected_repo,
                )
                continue
            if stored_repos and returned_repo != expected_repo:
                logger.warning(
                    "Skipping #%s: response missing canonical repository confirmation for %s",
                    number, expected_repo,
                )
                continue
            if issue.is_pr:
                logger.warning("Skipping #%s: it is a pull request", number)
                continue
            events = fetch_events(session, repo, number)
            if events is None:
                logger.warning("Skipping #%s: events not found", number)
                continue
        except ValueError as exc:
            logger.warning("Skipping #%s: %s", number, exc)
            continue
        except RateLimited as exc:
            logger.warning("GitHub rate limit or access refusal (%s) at #%s; stopping early", exc, number)
            break
        save_ground_truth(issue, events)
        refreshed += 1
    return refreshed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh shadow-mode ground truth (read-only on GitHub).")
    parser.add_argument("--repo", default="streamlit/streamlit")
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args(argv)

    shadow_store.init_db()
    issue_numbers = shadow_store.pending_ground_truth(args.limit)
    if not issue_numbers:
        print("No shadow issues are waiting for ground truth.")
        return 0
    stored_urls = shadow_store.prediction_urls(issue_numbers)

    with requests.Session() as session:
        session.headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                                "User-Agent": "issue-triage-research"})
        token = resolve_token()
        if token:
            session.headers["Authorization"] = f"Bearer {token}"
        else:
            print("No GitHub token found; reading unauthenticated (60 requests/hour).")
        refreshed = refresh(session, args.repo, issue_numbers, stored_urls=stored_urls)

    print(f"Refreshed {refreshed} of {len(issue_numbers)} pending issues.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
