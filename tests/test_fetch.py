import json
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
import requests

import fetch_issues as fetch
import github_client
from github_client import GitHub


def issue(number, labels=(), user="alice"):
    return {
        "number": number, "title": f"Issue {number}", "body": None,
        "created_at": f"2026-01-{number:02d}T00:00:00Z",
        "closed_at": "2026-02-01T00:00:00Z", "updated_at": "2026-02-01T00:00:00Z",
        "state_reason": "completed", "author_association": "NONE", "comments": 0,
        "html_url": f"https://example.test/issues/{number}",
        "user": {"login": user, "type": "User"},
        "labels": [{"name": label} for label in labels],
    }


def response(items, *, status=200, headers=None):
    result = requests.Response()
    result.status_code = status
    result.headers.update(headers or {})
    result._content = json.dumps(items).encode()
    return result


def client(monkeypatch, responses):
    gh = GitHub(token="offline-test-placeholder")
    get = Mock(side_effect=responses)
    monkeypatch.setattr(gh.s, "get", get)
    return gh, get


def test_filter_pr_uses_key_presence():
    assert fetch.is_issue(issue(1))
    assert not fetch.is_issue({**issue(2), "pull_request": {}})


def test_slim_preserves_dataset_fields_without_mutating_input():
    original = issue(1, ["area:charts"])
    original["unneeded"] = "discard"
    result = fetch.slim(original)
    assert result == {
        "number": 1, "title": "Issue 1", "body": None,
        "created_at": "2026-01-01T00:00:00Z", "closed_at": "2026-02-01T00:00:00Z",
        "updated_at": "2026-02-01T00:00:00Z", "state_reason": "completed",
        "author_association": "NONE", "comments": 0,
        "html_url": "https://example.test/issues/1", "user": "alice", "user_type": "User",
        "labels": ["area:charts"],
    }
    assert original["user"] == {"login": "alice", "type": "User"}
    assert fetch.slim({"user": None})["user"] is None


def test_fetch_skips_prs_stops_at_n_and_counts_requested_pages(monkeypatch):
    gh, get = client(monkeypatch, [
        response([{**issue(9), "pull_request": {}}], headers={
            "Link": '<https://api.github.com/page2>; rel="next"'}),
        response([issue(8), {**issue(7), "pull_request": None}, issue(6), issue(5)], headers={
            "Link": '<https://api.github.com/page3>; rel="next"'}),
    ])
    stats = {}
    assert [it["number"] for it in fetch.fetch_issues(gh, 2, stats=stats)] == [8, 6]
    assert stats == {"n_prs_skipped": 2, "pages_fetched": 2}
    assert get.call_count == 2
    assert get.call_args_list[0].args == ("https://api.github.com/repos/streamlit/streamlit/issues",)
    assert get.call_args_list[0].kwargs["params"] == {
        "state": "closed", "sort": "created", "direction": "desc", "per_page": 100,
    }
    assert get.call_args_list[1].kwargs["params"] is None


def test_fetch_returns_available_issues_when_repository_exhausted(monkeypatch):
    gh, _ = client(monkeypatch, [response([issue(1)])])
    assert len(fetch.fetch_issues(gh, 3)) == 1


@pytest.mark.parametrize("n", [0, -1])
def test_fetch_rejects_nonpositive_n_before_request(monkeypatch, n):
    gh, get = client(monkeypatch, [])
    with pytest.raises(ValueError):
        fetch.fetch_issues(gh, n)
    get.assert_not_called()


def test_paginate_follows_link_and_drops_initial_params(monkeypatch):
    gh = GitHub(token="offline-test-placeholder")
    get = Mock(side_effect=[
        response([{"id": 1}], headers={
            "Link": '<https://api.github.com/items?page=2>; rel="next", '
                    '<https://api.github.com/items?page=2>; rel="last"'}),
        response([{"id": 2}]),
    ])
    monkeypatch.setattr(gh, "get", get)
    assert list(gh.paginate("/items", {"state": "closed"})) == [{"id": 1}, {"id": 2}]
    assert get.call_args_list[0].kwargs["params"] == {"state": "closed", "per_page": 100}
    assert get.call_args_list[1].args == ("https://api.github.com/items?page=2",)
    assert get.call_args_list[1].kwargs["params"] is None


@pytest.mark.parametrize(("status", "headers", "seconds"), [
    (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "110"}, 12),
    (429, {"Retry-After": "7"}, 8),
])
def test_rate_limit_sleeps_then_retries(monkeypatch, status, headers, seconds):
    gh, get = client(monkeypatch, [response({}, status=status, headers=headers), response({"ok": True})])
    sleep = Mock()
    monkeypatch.setattr(github_client.time, "sleep", sleep)
    monkeypatch.setattr(github_client.time, "time", lambda: 100)
    assert gh.get("/items").json() == {"ok": True}
    sleep.assert_called_once_with(seconds)
    assert get.call_count == 2


def test_extract_label_events_is_pure():
    events = [
        {"event": "closed"},
        {"event": "labeled", "label": {"name": "area:charts"},
         "actor": {"login": "alice"}, "created_at": "2026-01-01T00:00:00Z"},
        {"event": "unlabeled", "label": {"name": "area:charts"},
         "actor": None, "created_at": "2026-01-02T00:00:00Z"},
    ]
    assert fetch.extract_label_events(events) == [
        {"event": "labeled", "label": "area:charts", "actor": "alice", "created_at": "2026-01-01T00:00:00Z"},
        {"event": "unlabeled", "label": "area:charts", "actor": None, "created_at": "2026-01-02T00:00:00Z"},
    ]
    assert events[1]["label"] == {"name": "area:charts"}


def test_events_create_cache_and_second_run_avoids_api(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    gh, get = client(monkeypatch, [response([
        {"event": "closed"},
        {"event": "labeled", "label": {"name": "area:charts"}, "actor": None,
         "created_at": "2026-01-01T00:00:00Z"},
    ])])
    events = fetch.fetch_label_events(gh, 1)
    assert events == [{"event": "labeled", "label": "area:charts", "actor": None,
                       "created_at": "2026-01-01T00:00:00Z"}]
    assert json.loads((tmp_path / "events/1.json").read_text()) == events
    assert fetch.fetch_label_events(gh, 1) == events
    assert get.call_count == 1


def test_empty_event_cache_also_avoids_api(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    (tmp_path / "events").mkdir()
    (tmp_path / "events/1.json").write_text("[]")
    gh, get = client(monkeypatch, [])
    assert fetch.fetch_label_events(gh, 1) == []
    get.assert_not_called()


def test_interrupted_event_pagination_does_not_cache_partial_history(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    gh = GitHub(token="offline-test-placeholder")
    first = response([
        {"event": "labeled", "label": {"name": "area:a"}, "actor": None,
         "created_at": "2026-01-01T00:00:00Z"},
    ], headers={"Link": '<https://api.github.com/events?page=2>; rel="next"'})
    get = Mock(side_effect=[first, RuntimeError("interrupted")])
    monkeypatch.setattr(gh, "get", get)
    with pytest.raises(RuntimeError, match="interrupted"):
        fetch.fetch_label_events(gh, 1)
    assert not (tmp_path / "events/1.json").exists()
    get.side_effect = [first, response([
        {"event": "unlabeled", "label": {"name": "area:a"}, "actor": None,
         "created_at": "2026-01-02T00:00:00Z"},
    ])]
    assert [event["event"] for event in fetch.fetch_label_events(gh, 1)] == ["labeled", "unlabeled"]
    assert len(json.loads((tmp_path / "events/1.json").read_text())) == 2


def test_interrupted_issue_fetch_preserves_previous_snapshot(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    path = tmp_path / "issues.jsonl"
    path.write_text("previous snapshot\n")
    gh = GitHub(token="offline-test-placeholder")
    monkeypatch.setattr(gh, "get", Mock(side_effect=[
        response([issue(1)], headers={"Link": '<https://api.github.com/page2>; rel="next"'}),
        RuntimeError("interrupted"),
    ]))
    monkeypatch.setattr(fetch, "GitHub", lambda: gh)
    monkeypatch.setattr("sys.argv", ["fetch_issues.py", "--n", "2"])
    with pytest.raises(RuntimeError, match="interrupted"):
        fetch.main()
    assert path.read_text() == "previous snapshot\n"
    assert not (tmp_path / "fetch_meta.json").exists()


def test_atomic_write_failure_preserves_old_file(monkeypatch, tmp_path):
    path = tmp_path / "issues.jsonl"
    path.write_text("previous snapshot\n")

    def interrupted(*args):
        raise OSError("interrupted before replace")

    monkeypatch.setattr(fetch.os, "replace", interrupted)
    with pytest.raises(OSError, match="interrupted"):
        fetch.atomic_write(path, "new snapshot\n")
    assert path.read_text() == "previous snapshot\n"
    assert list(tmp_path.iterdir()) == [path]


def test_main_writes_snapshot_metadata_and_resumes_events(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    (tmp_path / "events").mkdir()
    (tmp_path / "events/2.json").write_text("[]")
    gh, get = client(monkeypatch, [
        response([{**issue(3), "pull_request": {}}, issue(2), issue(1)]), response([]),
    ])
    monkeypatch.setattr(fetch, "GitHub", lambda: gh)
    monkeypatch.setattr("sys.argv", ["fetch_issues.py", "--n", "2", "--workers", "1"])
    fetch.main()
    snapshot = [json.loads(line) for line in (tmp_path / "issues.jsonl").read_text().splitlines()]
    assert [it["number"] for it in snapshot] == [2, 1]
    meta = json.loads((tmp_path / "fetch_meta.json").read_text())
    fetched_at = datetime.fromisoformat(meta.pop("fetched_at"))
    assert fetched_at.utcoffset() == timezone.utc.utcoffset(fetched_at)
    assert meta == {
        "repo": "streamlit/streamlit", "n_issues": 2, "n_prs_skipped": 1, "pages_fetched": 1,
        "oldest_created_at": "2026-01-01T00:00:00Z", "newest_created_at": "2026-01-02T00:00:00Z",
    }
    assert get.call_count == 2
    assert "offline-test-placeholder" not in capsys.readouterr().out


@pytest.fixture
def report_data():
    issues = [fetch.slim(issue(n, labels)) for n, labels in [
        (5, ["area:b", "feature:x"]), (1, ["area:a", "area:a", "feature:x"]),
        (4, []), (3, ["feature:y"]), (2, ["area:a", "area:b", "feature:x", "feature:y"]),
    ]]
    events = {it["number"]: [] for it in issues}
    events[1] = [
        {"event": "labeled", "label": "area:a", "actor": "alice"},
        {"event": "unlabeled", "label": "area:a", "actor": "alice"},
        {"event": "labeled", "label": "area:removed", "actor": "maintainer"},
        {"event": "labeled", "label": "feature:x", "actor": "alice"},
    ]
    events[2] = [
        {"event": "labeled", "label": "area:a", "actor": "ReleaseBOT[bot]"},
        {"event": "labeled", "label": "area:b", "actor": "maintainer"},
    ]
    return issues, events


def test_report_counts_labels_splits_coverage_and_assignment_events(report_data):
    import label_report

    summary = label_report.summarize(*report_data)
    assert summary["n_issues"] == 5
    assert (summary["n_old"], summary["n_new"]) == (4, 1)
    assert summary["oldest_created_at"] == "2026-01-01T00:00:00Z"
    assert summary["newest_created_at"] == "2026-01-05T00:00:00Z"
    assert summary["area"] == {
        "labels": [{"label": "area:a", "total": 2, "old": 2, "new": 0},
                   {"label": "area:b", "total": 2, "old": 1, "new": 1}],
        "issues_with_labels": 3, "issues_with_multiple": 1,
        "actors": {"author": 1, "bot": 1, "other": 2},
    }
    assert summary["feature"]["labels"] == [
        {"label": "feature:x", "total": 3, "old": 2, "new": 1},
        {"label": "feature:y", "total": 2, "old": 2, "new": 0},
    ]
    assert summary["feature"]["issues_with_labels"] == 4
    assert summary["feature"]["issues_with_multiple"] == 1


def test_report_main_reads_fixture_and_prints_saved_markdown(monkeypatch, tmp_path, capsys, report_data):
    import label_report

    issues, events = report_data
    raw = tmp_path / "raw"
    (raw / "events").mkdir(parents=True)
    (raw / "issues.jsonl").write_text("\n".join(json.dumps(it) for it in issues), encoding="utf-8")
    for number, history in events.items():
        (raw / "events" / f"{number}.json").write_text(json.dumps(history), encoding="utf-8")
    output = tmp_path / "reports/label_counts.md"
    monkeypatch.setattr(label_report, "RAW", raw)
    monkeypatch.setattr(label_report, "OUT", output)
    label_report.main()
    markdown = output.read_text(encoding="utf-8")
    assert capsys.readouterr().out == markdown + "\n"
    assert "| area:a | 2 | 2 | 0 |" in markdown
    assert "| feature:x | 3 | 2 | 1 |" in markdown
    assert "2026-01-01T00:00:00Z" in markdown
    assert "2026-01-05T00:00:00Z" in markdown
    assert "| author | 1 |" in markdown
    assert "| bot | 1 |" in markdown
    assert "| other | 2 |" in markdown


def test_report_feature_top15_retains_full_coverage():
    import label_report

    issues = [fetch.slim(issue(1, [f"feature:{n:02d}" for n in range(16)]))]
    summary = label_report.summarize(issues, {1: []})
    markdown = label_report.render_markdown(summary)
    assert markdown.count("| feature:") == 15
    assert "feature:15" not in markdown
    assert summary["feature"]["issues_with_labels"] == 1


def test_report_empty_snapshot():
    import label_report

    summary = label_report.summarize([], {})
    assert summary["n_issues"] == 0
    assert summary["oldest_created_at"] is None
    assert summary["area"]["actors"] == {"author": 0, "bot": 0, "other": 0}
    assert "N/A" in label_report.render_markdown(summary)


def test_report_missing_events_does_not_publish_incomplete_counts(monkeypatch, tmp_path):
    import label_report

    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "issues.jsonl").write_text(json.dumps(fetch.slim(issue(1))), encoding="utf-8")
    output = tmp_path / "label_counts.md"
    output.write_text("previous report", encoding="utf-8")
    monkeypatch.setattr(label_report, "RAW", raw)
    monkeypatch.setattr(label_report, "OUT", output)
    with pytest.raises(FileNotFoundError):
        label_report.main()
    assert output.read_text() == "previous report"


def test_report_resolves_timestamp_ties_by_number_and_bot_authors_as_bots():
    import label_report

    issues = [fetch.slim(issue(n, [f"area:{n}"], user="triage-bot")) for n in [5, 4, 3, 2, 1]]
    for it in issues:
        it["created_at"] = "2026-01-01T00:00:00Z"
    events = {n: [] for n in range(1, 6)}
    events[1] = [{"event": "labeled", "label": "area:1", "actor": "triage-bot"},
                 {"event": "labeled", "label": "area:1", "actor": None}]
    summary = label_report.summarize(issues, events)
    assert summary["area"]["labels"][-1] == {"label": "area:5", "total": 1, "old": 0, "new": 1}
    assert summary["area"]["actors"] == {"author": 0, "bot": 1, "other": 1}
