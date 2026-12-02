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


def _get(session: requests.Session, url: str) -> requests.Response | None:
    """GET one page. Return None when the resource no longer exists."""
    response = session.get(url, timeout=TIMEOUT)
    if response.status_code in (403, 429):
        raise RateLimited(f"HTTP {response.status_code}")
    if response.status_code in (404, 410):  # 410: the issue was deleted
        return None
    response.raise_for_status()
    return response


def fetch_issue(session: requests.Session, repo: str, number: int) -> GitHubIssue | None:
    response = _get(session, f"{API}/repos/{repo}/issues/{number}")
    return None if response is None else GitHubIssue.model_validate(response.json())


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


def refresh(session: requests.Session, repo: str, issue_numbers: list[int]) -> int:
    """Update ground truth issue by issue, so progress survives a rate limit. Return the count."""
    refreshed = 0
    for number in issue_numbers:
        try:
            issue = fetch_issue(session, repo, number)
            # A transferred issue redirects to a different number in another repository.
            if issue is None or issue.number != number:
                logger.warning("Skipping #%s: not found in %s", number, repo)
                continue
            if issue.is_pr:
                logger.warning("Skipping #%s: it is a pull request", number)
                continue
            events = fetch_events(session, repo, number)
            if events is None:
                logger.warning("Skipping #%s: events not found", number)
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

    with requests.Session() as session:
        session.headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                                "User-Agent": "issue-triage-research"})
        token = resolve_token()
        if token:
            session.headers["Authorization"] = f"Bearer {token}"
        else:
            print("No GitHub token found; reading unauthenticated (60 requests/hour).")
        refreshed = refresh(session, args.repo, issue_numbers)

    print(f"Refreshed {refreshed} of {len(issue_numbers)} pending issues.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
