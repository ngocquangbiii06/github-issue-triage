from importlib import import_module
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import shadow_store
from llm_classifier import MissingAPIKey, QuotaExhausted


def issue(number, labels=("type:bug",), **fields):
    return {
        "number": number,
        "title": f"Issue {number}",
        "body": "### Summary\nChart is blank\n\n### Debug Info\nBrowser details",
        "created_at": "2026-11-01T00:00:00Z",
        "html_url": f"https://github.com/streamlit/streamlit/issues/{number}",
        "state": "open",
        "labels": [{"name": label} for label in labels],
        **fields,
    }


def label_event(label, actor, at="2026-11-02T00:00:00Z", **fields):
    return {"event": "labeled", "label": {"name": label}, "actor": {"login": actor},
            "created_at": at, **fields}


def successful_prediction():
    return {"status": "ok", "component": "charts_media", "form_type_guess": "enhancement",
            "is_misfiled": True, "confidence": 0.9, "needs_human": False,
            "latency_ms": 12.5, "prompt_tokens": 100, "completion_tokens": 20}


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'shadow.db').as_posix()}")


@pytest.fixture
def api(db, tmp_path, monkeypatch, request):
    predictor = import_module("predictor_api")
    path = tmp_path / "tfidf_component.joblib"
    if getattr(request, "param", None) != "missing_model":
        path.touch()
    classifier = Mock()
    classifier.classify.return_value = successful_prediction()
    llm_factory = Mock(return_value=classifier)
    tfidf = Mock(classes_=["data_display", "charts_media"])
    tfidf.predict_proba.return_value = [[0.2, 0.8]]
    monkeypatch.setattr(predictor, "TFIDF_MODEL_PATH", path)
    monkeypatch.setattr(predictor, "LLMClassifier", llm_factory)
    model_loader = Mock(return_value=tfidf)
    monkeypatch.setattr(predictor.joblib, "load", model_loader)
    with TestClient(predictor.app) as client:
        yield client, llm_factory, model_loader
    shadow_store.init_db().dispose()


def post_run(client, *issues, **fields):
    response = client.post("/shadow/run", json={"issues": issues, **fields})
    assert response.status_code == 200, response.text
    return response.json()


def rows_for(table, key):
    with shadow_store.init_db().connect() as connection:
        return {row[key]: row for row in connection.execute(select(table)).mappings()}


def test_run_is_lazy_skips_prs_and_dedupes_by_model_and_prompt(api):
    client, llm_factory, model_loader = api
    health = client.get("/health").json()
    assert set(health) == {"status", "model", "prompt_version", "tfidf_loaded", "db"}
    assert health["status"] == "ok"
    assert health["db"] == "sqlite"
    assert health["tfidf_loaded"] is True
    model_loader.assert_called_once()
    llm_factory.assert_not_called()
    shadow_store.upsert_prediction(1, health["model"], "older_prompt", status="ok")

    summary = post_run(client, issue(1), issue(2, pull_request={}), issue(1))
    assert (summary["n_seen"], summary["n_new"], summary["n_predicted"]) == (3, 1, 1)
    classified = llm_factory.return_value.classify.call_args.args[0]
    assert classified["number"] == 1
    assert classified["template_label"] == "bug"
    assert classified["text_component"] == "Issue 1\n\nChart is blank"
    model_loader.return_value.predict_proba.assert_called_once_with([classified["text_component"]])

    assert post_run(client, issue(1))["n_new"] == 0
    llm_factory.return_value.classify.assert_called_once()
    rows = rows_for(shadow_store.predictions, "prompt_version")
    assert len(rows) == 2
    row = rows[health["prompt_version"]]
    assert row["issue_number"] == 1
    assert row["form_label"] == "bug"
    assert row["tfidf_component"] == "charts_media"
    assert row["tfidf_proba"] == 0.8
    assert row["prompt_tokens"] == 100
    assert row["raw_json"] == successful_prediction()


def test_max_predict_limits_attempts_and_default_is_twenty(api):
    client, llm_factory, _ = api
    assert post_run(client, issue(1), max_predict=0)["n_predicted"] == 0
    llm_factory.assert_not_called()
    assert client.post("/shadow/run", json={"issues": [issue(1)], "max_predict": -1}).status_code == 422

    summary = post_run(client, issue(1), issue(2), issue(3), max_predict=2)
    assert (summary["n_new"], summary["n_predicted"]) == (3, 2)
    assert set(rows_for(shadow_store.predictions, "issue_number")) == {1, 2}
    assert post_run(client, *(issue(n) for n in range(3, 25)))["n_predicted"] == 20


def test_quota_marks_remaining_issues_and_next_run_resumes(api):
    client, llm_factory, _ = api
    classify = llm_factory.return_value.classify
    classify.side_effect = [successful_prediction(), QuotaExhausted("quota")]
    issues = [issue(n) for n in (1, 2, 3, 4)]
    summary = post_run(client, *issues, max_predict=3)
    assert (summary["n_predicted"], summary["n_skipped_quota"]) == (1, 3)
    assert classify.call_count == 2
    assert {n: row["status"] for n, row in rows_for(shadow_store.predictions, "issue_number").items()} == {
        1: "ok", 2: "skipped_quota", 3: "skipped_quota", 4: "skipped_quota",
    }
    run = rows_for(shadow_store.runs, "run_id")[summary["run_id"]]
    assert run["finished_at"] is not None
    assert run["n_skipped_quota"] == 3
    assert run["error"]

    classify.side_effect = None
    assert post_run(client, *issues)["n_predicted"] == 3
    assert [call.args[0]["number"] for call in classify.call_args_list] == [1, 2, 2, 3, 4]
    stats = client.get("/shadow/stats").json()
    assert stats["n_skipped_quota"] == 0
    assert stats["n_runs"] == 2


@pytest.mark.parametrize("api", ["missing_model"], indirect=True)
def test_missing_tfidf_model_still_predicts(api):
    client, _, model_loader = api
    assert client.get("/health").json()["tfidf_loaded"] is False
    model_loader.assert_not_called()
    assert post_run(client, issue(1))["n_predicted"] == 1
    row = rows_for(shadow_store.predictions, "issue_number")[1]
    assert row["tfidf_component"] is row["tfidf_proba"] is None


def test_missing_groq_key_records_retryable_error(api):
    client, llm_factory, _ = api
    llm_factory.side_effect = MissingAPIKey("Missing GROQ_API_KEY")
    summary = post_run(client, issue(1), issue(2), max_predict=1)
    assert (summary["n_errors"], summary["n_predicted"]) == (1, 0)
    assert "GROQ_API_KEY" in summary["error"]
    row = rows_for(shadow_store.predictions, "issue_number")[1]
    assert row["status"] == "error"
    assert "GROQ_API_KEY" in row["raw_json"]["error"]
    assert row["tfidf_component"] == "charts_media"

    llm_factory.side_effect = None
    assert post_run(client, issue(1), issue(2))["n_predicted"] == 2


def test_ground_truth_filters_latest_bot_labels_and_stats_measure_agreement(api):
    client, _, _ = api
    post_run(client, issue(1), issue(2))
    pending_url = "/shadow/pending_ground_truth"
    assert client.get(pending_url, params={"limit": 1}).json() == {"issue_numbers": [1]}
    assert client.get(pending_url).json() == {"issue_numbers": [1, 2]}

    response = client.post("/shadow/ground_truth", json={
        "issues": [issue(1, ("type:bug", "type:enhancement", "feature:st.image", "feature:st.button")),
                   issue(2)],
        "events": {"1": [
            label_event("feature:st.button", "github-actions[bot]"),
            label_event("feature:st.button", "maintainer", "2026-11-01T01:00:00Z"),
            label_event("type:bug", "author", "2026-11-01T00:00:01Z"),
            label_event("type:bug", "github-actions[bot]"),
            label_event("type:enhancement", "maintainer"),
            label_event("feature:st.image", "maintainer"),
            {"event": "closed", "created_at": "2026-11-02T00:00:00Z", "actor": None},
        ]},
    })
    assert response.status_code == 200
    row = rows_for(shadow_store.ground_truth, "issue_number")[1]
    assert row["human_feature_labels"] == ["feature:st.image"]
    assert row["component"] == "charts_media"
    assert row["type_label"] == "enhancement"
    assert row["template_label"] == "bug"
    assert row["misfiled"] is True
    assert row["state"] == "open"
    assert client.get(pending_url).json() == {"issue_numbers": [2]}

    stats = client.get("/shadow/stats").json()
    assert stats["n_predicted_issues"] == 2
    assert stats["n_with_ground_truth"] == 1
    assert stats["component_agreement"] == {"n": 1, "rate": 1.0}
    assert stats["misfiled_agreement"] == {"n": 1, "rate": 1.0}


def test_report_reads_database_and_lists_recent_runs(db, tmp_path):
    report = import_module("shadow_report")
    path = tmp_path / "reports" / "shadow_mode.md"
    report.main(path)
    empty = path.read_text(encoding="utf-8")
    assert empty.splitlines()[0] == "Shadow mode: 0 issue đã dự đoán"
    assert "chưa có" in empty

    shadow_store.upsert_prediction(
        1, "model", "prompt", status="ok", component_pred="charts_media", misfiled_pred=False,
        fetched_at="2026-11-01T00:00:00Z",
    )
    shadow_store.upsert_ground_truth(1, component="charts_media", misfiled=True)
    run = shadow_store.start_run()
    shadow_store.finish_run(run, n_seen=2, n_new=2, n_predicted=1, n_skipped_quota=1, error="quota")
    report.main(path)
    rendered = path.read_text(encoding="utf-8")
    assert rendered.splitlines()[0] == "Shadow mode: 1 issue đã dự đoán"
    assert "2026-11-01T00:00:00+00:00" in rendered
    assert "100.0% (n=1)" in rendered
    assert "0.0% (n=1)" in rendered
    assert "quota |" in rendered
    shadow_store.init_db().dispose()
