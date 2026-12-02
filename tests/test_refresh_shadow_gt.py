import ast
import json
import re
import subprocess
from importlib import import_module
from pathlib import Path

import pytest
import requests
from sqlalchemy import select


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "refresh_shadow_gt.py"
API = "https://api.github.com/repos/streamlit/streamlit"
FAKE_TOKEN = "fake-token-value"


@pytest.fixture
def script(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    return import_module("refresh_shadow_gt")


@pytest.fixture
def store(tmp_path, monkeypatch):
    shadow_store = import_module("shadow_store")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'shadow.db'}")
    engine = shadow_store.init_db()
    try:
        yield shadow_store, engine
    finally:
        engine.dispose()


@pytest.fixture(autouse=True)
def no_credentials(monkeypatch):
    """Never let a test see the developer's real token or run the real gh CLI."""
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    def gh_missing(*args, **kwargs):
        raise FileNotFoundError("gh")

    monkeypatch.setattr(subprocess, "run", gh_missing)


def reply(payload, status=200, headers=None):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(payload).encode("utf-8")
    response.headers.update(headers or {})
    return response


def serve(monkeypatch, routes):
    """Answer Session.get from a URL table and record (url, Authorization) per call."""
    calls = []

    def get(session, url, **kwargs):
        calls.append((url, session.headers.get("Authorization")))
        return routes[url]

    monkeypatch.setattr(requests.Session, "get", get)
    return calls


def issue(number, labels=(), **extra):
    return {"number": number, "state": "closed", "created_at": "2026-11-01T00:00:00Z",
            "labels": [{"name": name, "color": "ffffff"} for name in labels], **extra}


def labeled(label, actor, created_at):
    return {"event": "labeled", "label": {"name": label}, "actor": {"login": actor, "id": 1},
            "created_at": created_at}


def events_url(number):
    return f"{API}/issues/{number}/events?per_page=100"


def truth_rows(store):
    db, engine = store
    with engine.connect() as connection:
        rows = connection.execute(select(db.ground_truth)).mappings()
        return {row["issue_number"]: {k: v for k, v in row.items() if k != "checked_at"} for row in rows}


def predicted(store, *numbers):
    db, _ = store
    for number in numbers:
        db.upsert_prediction(number, "model-a", "v1", status="ok")


def test_no_pending_issues_makes_no_http_or_gh_calls(script, store, monkeypatch, capsys):
    def unexpected(*args, **kwargs):
        raise AssertionError("nothing is pending, so nothing should be called")

    monkeypatch.setattr(requests.Session, "get", unexpected)
    monkeypatch.setattr(subprocess, "run", unexpected)

    assert script.main([]) == 0
    assert "No shadow issues" in capsys.readouterr().out


def test_paginated_events_exclude_bot_labels(script, store, monkeypatch, capsys):
    predicted(store, 101)
    monkeypatch.setenv("GITHUB_TOKEN", FAKE_TOKEN)
    current = issue(101, ("type:bug", "feature:st.dataframe", "feature:charts"))
    first_page = [
        labeled("type:bug", "github-actions[bot]", "2026-11-01T00:00:03Z"),
        labeled("type:enhancement", "reporter", "2026-11-01T00:00:05Z"),
        labeled("feature:charts", "github-actions[bot]", "2026-11-01T00:00:10Z"),
    ]
    second_page = [
        labeled("feature:st.dataframe", "maintainer", "2026-11-02T00:00:00Z"),
        labeled("type:bug", "maintainer", "2026-11-02T00:00:01Z"),
        {"event": "closed", "actor": None, "created_at": "2026-11-03T00:00:00Z"},
    ]
    next_url = "https://api.github.com/repositories/1/issues/101/events?per_page=100&page=2"
    calls = serve(monkeypatch, {
        f"{API}/issues/101": reply(current),
        events_url(101): reply(first_page, headers={"Link": f'<{next_url}>; rel="next"'}),
        next_url: reply(second_page),
    })

    assert script.main([]) == 0

    assert [url for url, _ in calls] == [f"{API}/issues/101", events_url(101), next_url]
    assert {auth for _, auth in calls} == {f"Bearer {FAKE_TOKEN}"}
    output = capsys.readouterr()
    assert "Refreshed 1 of 1" in output.out
    assert FAKE_TOKEN not in output.out + output.err
    row = truth_rows(store)[101]
    assert row == {
        "issue_number": 101, "human_feature_labels": ["feature:st.dataframe"],
        "component": "data_display", "type_label": "bug", "template_label": "enhancement",
        "misfiled": True, "state": "closed",
    }

    # The script must record exactly what the predictor endpoint records for the same snapshot.
    api = import_module("predictor_api")
    api.update_ground_truth(api.GroundTruthPayload(issues=[current], events={101: first_page + second_page}))
    assert truth_rows(store)[101] == row


def test_skips_pull_requests_missing_and_transferred_issues(script, store, monkeypatch, capsys):
    predicted(store, 1, 2, 3, 4, 5, 6)
    calls = serve(monkeypatch, {
        f"{API}/issues/6": reply({"message": "This issue was deleted"}, status=410),
        f"{API}/issues/1": reply(issue(1, pull_request={"url": "x"})),
        f"{API}/issues/2": reply({"message": "Not Found"}, status=404),
        f"{API}/issues/3": reply(issue(3)),
        events_url(3): reply({"message": "Not Found"}, status=404),
        # requests follows the redirect of a transferred issue to a different number.
        f"{API}/issues/4": reply(issue(999)),
        f"{API}/issues/5": reply(issue(5)),
        events_url(5): reply([]),
    })

    assert script.main([]) == 0

    assert set(truth_rows(store)) == {5}
    assert events_url(1) not in [url for url, _ in calls]
    assert "Refreshed 1 of 6" in capsys.readouterr().out


@pytest.mark.parametrize("status", [403, 429])
def test_unauthenticated_rate_limit_stops_cleanly(script, store, monkeypatch, capsys, caplog, status):
    predicted(store, 1, 2, 3)
    calls = serve(monkeypatch, {
        f"{API}/issues/1": reply(issue(1)),
        events_url(1): reply([]),
        f"{API}/issues/2": reply(issue(2)),
        events_url(2): reply({"message": "rate limit"}, status=status),
    })

    assert script.main([]) == 0

    assert len(calls) == 4  # issue 3 is never requested
    assert {auth for _, auth in calls} == {None}
    assert set(truth_rows(store)) == {1}
    assert "rate limit" in caplog.text.lower()
    output = capsys.readouterr().out
    assert "unauthenticated" in output
    assert "Refreshed 1 of 3" in output


@pytest.mark.parametrize(("returncode", "stdout", "expected"), [
    (0, f"{FAKE_TOKEN}\n", f"Bearer {FAKE_TOKEN}"),
    (0, "\n", None),
    (1, "not logged in", None),
])
def test_gh_cli_token_fallback(script, store, monkeypatch, capsys, returncode, stdout, expected):
    predicted(store, 7)
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, returncode, stdout=stdout, stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    calls = serve(monkeypatch, {f"{API}/issues/7": reply(issue(7)), events_url(7): reply([])})

    assert script.main([]) == 0

    assert commands == [["gh", "auth", "token"]]
    assert {auth for _, auth in calls} == {expected}
    assert FAKE_TOKEN not in capsys.readouterr().out


def test_repo_and_limit_arguments(script, store, monkeypatch):
    predicted(store, 1, 2)
    base = "https://api.github.com/repos/octo/demo/issues/1"
    calls = serve(monkeypatch, {base: reply(issue(1)), f"{base}/events?per_page=100": reply([])})

    assert script.main(["--repo", "octo/demo", "--limit", "1"]) == 0
    assert len(calls) == 2


def test_prediction_urls_returns_distinct_non_empty_ok_urls(store):
    db, _ = store
    assert db.prediction_urls([]) == {}
    url = "https://github.com/streamlit/streamlit/issues/42"
    db.upsert_prediction(42, "model-a", "v1", status="ok", url=url)
    db.upsert_prediction(42, "model-a", "v2", status="ok", url=url)
    db.upsert_prediction(42, "model-b", "v1", status="ok", url="   ")
    db.upsert_prediction(42, "model-c", "v1", status="error", url="https://github.com/other/repo/issues/42")
    db.upsert_prediction(43, "model-a", "v1", status="ok", url=None)
    db.upsert_prediction(44, "model-a", "v1", status="ok", url="")
    assert db.prediction_urls([42, 43, 44, 99]) == {42: [url]}


def test_canonical_repo_verification_guards_against_mismatch(script, store, monkeypatch, capsys):
    db, _ = store
    db.upsert_prediction(
        42, "model-a", "v1", status="ok",
        url="https://github.com/streamlit/streamlit/issues/42",
    )

    # 1. Wrong --repo skips before making any HTTP call.
    wrong_repo_url = "https://api.github.com/repos/other/repo/issues/42"
    calls = serve(monkeypatch, {
        wrong_repo_url: reply(issue(42, repository_url="https://api.github.com/repos/other/repo")),
        f"{wrong_repo_url}/events?per_page=100": reply([]),
    })
    assert script.main(["--repo", "other/repo"]) == 0
    assert calls == []
    assert truth_rows(store) == {}
    assert "Refreshed 0 of 1" in capsys.readouterr().out

    # 2. Returned issue from another repository (via repository_url, html_url, or missing repo identity) is skipped.
    for payload in (
        issue(42, repository_url="https://api.github.com/repos/other/repo"),
        issue(42, html_url="https://github.com/other/repo/issues/42"),
        issue(42),
    ):
        calls = serve(monkeypatch, {
            f"{API}/issues/42": reply(payload),
            events_url(42): reply([]),
        })
        assert script.main(["--repo", "streamlit/streamlit"]) == 0
        assert [url for url, _ in calls] == [f"{API}/issues/42"]
        assert truth_rows(store) == {}
        assert "Refreshed 0 of 1" in capsys.readouterr().out

    # 3. Matching canonical repository writes ground truth.
    matching_issue = issue(
        42, ("feature:st.dataframe", "type:bug"),
        repository_url="https://api.github.com/repos/streamlit/streamlit",
        html_url="https://github.com/streamlit/streamlit/issues/42",
    )
    calls = serve(monkeypatch, {
        f"{API}/issues/42": reply(matching_issue),
        events_url(42): reply([
            labeled("feature:st.dataframe", "maintainer", "2026-11-01T00:05:00Z"),
            labeled("type:bug", "reporter", "2026-11-01T00:00:05Z"),
        ]),
    })
    assert script.main(["--repo", "streamlit/streamlit"]) == 0
    assert [url for url, _ in calls] == [f"{API}/issues/42", events_url(42)]
    assert truth_rows(store)[42]["component"] == "data_display"
    assert "Refreshed 1 of 1" in capsys.readouterr().out


def test_pagination_refuses_off_origin_link_without_leaking_token(script, store, monkeypatch, capsys, caplog):
    db, _ = store
    db.upsert_prediction(
        42, "model-a", "v1", status="ok",
        url="https://github.com/streamlit/streamlit/issues/42",
    )
    monkeypatch.setenv("GITHUB_TOKEN", FAKE_TOKEN)
    evil_next = "https://evil.example/events?page=2"
    matching_issue = issue(
        42, ("feature:st.dataframe",),
        repository_url="https://api.github.com/repos/streamlit/streamlit",
        html_url="https://github.com/streamlit/streamlit/issues/42",
    )
    calls = serve(monkeypatch, {
        f"{API}/issues/42": reply(matching_issue),
        events_url(42): reply([], headers={"Link": f'<{evil_next}>; rel="next"'}),
        evil_next: reply([]),
    })

    assert script.main(["--repo", "streamlit/streamlit"]) == 0

    called_urls = [url for url, _ in calls]
    assert called_urls == [f"{API}/issues/42", events_url(42)]
    assert evil_next not in called_urls
    assert truth_rows(store) == {}
    assert "off-origin" in caplog.text.lower()
    output = capsys.readouterr()
    assert "Refreshed 0 of 1" in output.out
    assert FAKE_TOKEN not in output.out + output.err


def test_script_is_get_only_and_has_no_tokens():
    source = SCRIPT.read_text(encoding="utf-8")
    nodes = list(ast.walk(ast.parse(source)))
    attributes = {node.attr for node in nodes if isinstance(node, ast.Attribute)}
    assert "get" in attributes
    assert not attributes & {"post", "put", "patch", "delete", "request", "send", "urlopen"}
    keywords = {kw.arg for node in nodes if isinstance(node, ast.Call) for kw in node.keywords}
    assert "method" not in keywords
    imported = {alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names}
    imported |= {node.module for node in nodes if isinstance(node, ast.ImportFrom)}
    assert not imported & {"urllib.request", "http.client", "httpx"}
    assert not re.search(r"(?:gh[pousr]_|github_pat_|gsk_)[A-Za-z0-9_]+", source)
