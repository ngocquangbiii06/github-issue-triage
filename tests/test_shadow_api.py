from importlib import import_module
from runpy import run_path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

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
    mode = getattr(request, "param", None)
    if mode in {"off", "llm_all"}:
        monkeypatch.setattr(import_module("shadow_config"), "SHADOW_LLM_POLICY", mode)
    monkeypatch.setenv("PREDICTOR_TOKEN", "fixture-token" if mode == "token" else "")
    prompt = tmp_path / "component_v2.md"
    prompt.write_text("fixture prompt", encoding="utf-8")
    monkeypatch.setattr(predictor.shadow_config, "SHADOW_PROMPT_PATH", prompt)
    path = tmp_path / "tfidf_component.joblib"
    if mode != "missing_model":
        path.touch()
    classifier = Mock()
    classifier.classify.return_value = successful_prediction()
    llm_factory = Mock(return_value=classifier)
    tfidf = Mock(classes_=["data_display", "charts_media", "runtime_state"])
    tfidf.predict_proba.return_value = [[0.3, 0.45, 0.25]]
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
    assert health["status"] == "ok"
    assert health["db"] == "sqlite"
    assert health["tfidf_loaded"] is True
    assert health["policy"] == "hybrid"
    assert health["tfidf_threshold"] == 0.5
    assert health["prompt_version"] == "component_v2"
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
    assert row["tfidf_proba"] == 0.45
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


@pytest.mark.parametrize("api", ["token"], indirect=True)
def test_token_required_on_both_post_endpoints(api):
    client, _, _ = api
    for path, payload in (("/shadow/run", {"issues": [issue(1)]}),
                          ("/shadow/ground_truth", {"issues": [issue(1)], "events": {"1": []}})):
        assert client.post(path, json=payload).status_code == 401
        assert client.post(path, json=payload, headers={"X-Predictor-Token": "wrong"}).status_code == 401
        assert client.post(path, json=payload, headers={"X-Predictor-Token": "fixture-token"}).status_code == 200
    assert client.get("/shadow/stats").status_code == 200


def test_max_predict_is_capped_server_side(api, monkeypatch):
    predictor = import_module("predictor_api")
    monkeypatch.setattr(predictor.shadow_config, "SHADOW_MAX_PREDICT_CAP", 2, raising=False)
    client, _, _ = api
    assert post_run(client, issue(1), issue(2), issue(3), max_predict=10_000)["n_predicted"] == 2
    assert post_run(client, issue(3), issue(4), issue(5))["n_predicted"] == 2


@pytest.mark.parametrize("change", ["prompt", "model", "threshold", "policy", "tfidf"])
def test_config_hash_changes_on_restart_and_reruns_predictions(api, monkeypatch, change):
    client, classifier, _ = api
    predictor = import_module("predictor_api")
    settings = predictor.shadow_config
    assert post_run(client, issue(1))["n_predicted"] == 1
    assert post_run(client, issue(1))["n_predicted"] == 0
    original = rows_for(shadow_store.predictions, "issue_number")[1]["config_hash"]

    if change == "prompt":
        settings.SHADOW_PROMPT_PATH.write_text("same path, new contents", encoding="utf-8")
    elif change == "model":
        monkeypatch.setattr(predictor.config, "DEFAULT_MODEL", "different-model")
    elif change == "threshold":
        monkeypatch.setattr(settings, "SHADOW_TFIDF_THRESHOLD", 0.55)
    elif change == "policy":
        monkeypatch.setattr(settings, "SHADOW_LLM_POLICY", "llm_all")
    else:
        predictor.TFIDF_MODEL_PATH.write_bytes(b"different model bytes")

    with TestClient(predictor.app) as restarted:
        assert post_run(restarted, issue(1))["n_predicted"] == 1
        assert post_run(restarted, issue(1))["n_predicted"] == 0
        row = rows_for(shadow_store.predictions, "model")[restarted.get("/health").json()["model"]]
        assert len(row["config_hash"]) == 64
        assert row["config_hash"] != original
    assert classifier.return_value.classify.call_count == 2


def test_misfiled_uses_body_and_ignores_bot_and_unknown_initial_events(api):
    client, factory, _ = api
    with_heading = issue(1, ("type:enhancement",), body="### Steps To Reproduce\nDetails")
    without_form = issue(2, (), body=None)
    assert post_run(client, with_heading, without_form)["n_predicted"] == 2
    rows = rows_for(shadow_store.predictions, "issue_number")
    assert rows[1]["form_label"] == "bug" and rows[1]["misfiled_pred"] is True
    assert rows[2]["form_label"] is None and rows[2]["misfiled_pred"] is None
    assert factory.return_value.classify.call_args_list[0].args[0]["template_label"] == "bug"

    response = client.post("/shadow/ground_truth", json={
        "issues": [with_heading, without_form],
        "events": {"1": [label_event("type:bug", "app[bot]", "2026-11-01T00:00:01Z"),
                         label_event("type:enhancement", "maintainer")],
                   "2": [{**label_event("type:bug", "unused", "2026-11-01T00:00:01Z"), "actor": None}]},
    })
    assert response.json() == {"n_updated": 2}
    assert all(row["misfiled"] is None and row["template_label"] is None
               for row in rows_for(shadow_store.ground_truth, "issue_number").values())
    stats = client.get("/shadow/stats").json()
    assert stats["n_ground_truth_checked"] == 2
    assert stats["n_scorable_component"] == stats["n_scorable_misfiled"] == 0


def test_shadow_preserves_raw_proposal_when_llm_routes_to_human(api):
    client, factory, _ = api
    factory.return_value.classify.return_value = {**successful_prediction(), "needs_human": True}
    assert post_run(client, issue(1))["n_predicted"] == 1
    row = rows_for(shadow_store.predictions, "issue_number")[1]
    assert row["component_pred"] == "charts_media"
    assert row["final_component"] is None


def test_hybrid_routes_by_threshold_and_measures_final_agreement(api):
    client, llm_factory, model_loader = api
    predict = model_loader.return_value.predict_proba
    predict.side_effect = [[[0.7, 0.2, 0.1]], [[0.5, 0.3, 0.2]], [[0.4, 0.35, 0.25]]]

    assert post_run(client, issue(1), issue(2), issue(3))["n_predicted"] == 3
    classify = llm_factory.return_value.classify
    classify.assert_called_once()
    assert classify.call_args.args[0]["number"] == 3
    llm_factory.assert_called_once_with(prompt_path=import_module("shadow_config").SHADOW_PROMPT_PATH,
                                       model=client.get("/health").json()["model"])

    rows = rows_for(shadow_store.predictions, "issue_number")
    assert [(rows[n]["route"], rows[n]["final_component"], rows[n]["misfiled_pred"]) for n in (1, 2, 3)] == [
        ("tfidf", "data_display", None), ("tfidf", "data_display", None), ("llm", "charts_media", True),
    ]
    assert all(row["policy"] == "hybrid" and row["tfidf_threshold"] == 0.5 for row in rows.values())
    for number in rows:
        shadow_store.upsert_ground_truth(number, component="data_display", misfiled=True)
    stats = client.get("/shadow/stats").json()
    assert stats["route_distribution"] == {"tfidf": 2, "llm": 1}
    assert stats["final_component_agreement"] == {"n": 3, "rate": 2 / 3}
    assert stats["misfiled_agreement"] == {"n": 1, "rate": 1.0}


@pytest.mark.parametrize(("api", "expected_route"), [("off", "tfidf"), ("llm_all", "llm")], indirect=["api"])
def test_explicit_policy_overrides_threshold(api, expected_route):
    client, llm_factory, model_loader = api
    predict = model_loader.return_value.predict_proba
    predict.side_effect = [[[0.8, 0.1, 0.1]], [[0.4, 0.35, 0.25]]]
    assert post_run(client, issue(1), issue(2))["n_predicted"] == 2
    assert predict.call_count == 2
    rows = rows_for(shadow_store.predictions, "issue_number").values()
    assert all(row["route"] == expected_route for row in rows)
    if expected_route == "tfidf":
        llm_factory.assert_not_called()
        assert all(row["misfiled_pred"] is None for row in rows)
        assert all(row["final_component"] == "data_display" for row in rows)
    else:
        assert llm_factory.return_value.classify.call_count == 2
        assert all(row["final_component"] == "charts_media" for row in rows)


def test_quota_falls_back_within_limit_and_next_run_can_use_llm(api):
    client, llm_factory, model_loader = api
    classify = llm_factory.return_value.classify
    classify.side_effect = [successful_prediction(), QuotaExhausted("quota")]
    predict = model_loader.return_value.predict_proba
    predict.side_effect = [[[0.4, 0.35, 0.25]]] * 3 + [[[0.7, 0.2, 0.1]]]
    issues = [issue(n) for n in (1, 2, 3, 4, 5)]
    summary = post_run(client, *issues, max_predict=4)
    assert (summary["n_predicted"], summary["n_skipped_quota"], summary["n_quota_fallback"]) == (4, 0, 2)
    assert classify.call_count == 2
    assert predict.call_count == 4
    rows = rows_for(shadow_store.predictions, "issue_number")
    assert {n: (row["status"], row["route"], row["final_component"]) for n, row in rows.items()} == {
        1: ("ok", "llm", "charts_media"), 2: ("ok", "tfidf_quota_fallback", "data_display"),
        3: ("ok", "tfidf_quota_fallback", "data_display"), 4: ("ok", "tfidf", "data_display"),
    }
    assert rows[2]["misfiled_pred"] is rows[3]["misfiled_pred"] is None
    run = rows_for(shadow_store.runs, "run_id")[summary["run_id"]]
    assert run["finished_at"] is not None
    assert run["n_quota_fallback"] == 2
    assert run["error"] == "quota_exhausted"

    classify.side_effect = None
    predict.side_effect = None
    assert post_run(client, *issues)["n_predicted"] == 1
    assert [call.args[0]["number"] for call in classify.call_args_list] == [1, 2, 5]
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


def test_shadow_config_reads_dev_threshold_and_environment(tmp_path, monkeypatch):
    config = import_module("shadow_config")
    path = tmp_path / "results_ensemble.json"
    path.write_text('{"dev":{"tfidf_threshold":{"threshold":0.63}},'
                    '"test":{"tfidf_threshold":{"threshold":0.9}}}', encoding="utf-8")
    assert config.load_tfidf_threshold(path) == 0.63

    prompt = tmp_path / "override.md"
    monkeypatch.setenv("SHADOW_LLM_POLICY", "off")
    monkeypatch.setenv("SHADOW_PROMPT_PATH", str(prompt))
    monkeypatch.setenv("SHADOW_MAX_PREDICT", "7")
    settings = run_path(config.__file__)
    assert settings["SHADOW_LLM_POLICY"] == "off"
    assert settings["SHADOW_PROMPT_PATH"] == prompt
    assert settings["SHADOW_MAX_PREDICT"] == 7


def test_shadow_config_warns_when_threshold_is_unavailable(tmp_path, caplog):
    config = import_module("shadow_config")
    path = tmp_path / "results_ensemble.json"
    assert config.load_tfidf_threshold(path) == 0.5
    assert "results_ensemble.json" in caplog.text and "0.5" in caplog.text
    path.write_text('{"dev":{"tfidf_threshold":{"threshold":true}}}', encoding="utf-8")
    assert config.load_tfidf_threshold(path) == 0.5


def test_old_shadow_database_is_upgraded_without_losing_rows(api):
    client, _, _ = api
    health = client.get("/health").json()
    engine = shadow_store.init_db()
    post_run(client, issue(1))
    new_columns = {
        "predictions": {"route", "final_component", "tfidf_threshold", "policy"},
        "runs": {"n_quota_fallback"},
    }
    with engine.begin() as connection:
        for table, columns in new_columns.items():
            existing = {column["name"] for column in inspect(connection).get_columns(table)}
            for column in columns & existing:
                connection.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN {column}")

    shadow_store.init_db()
    shadow_store.init_db()
    for table, columns in new_columns.items():
        assert columns <= {column["name"] for column in inspect(engine).get_columns(table)}
    assert post_run(client, issue(1), issue(2))["n_predicted"] == 1
    rows = rows_for(shadow_store.predictions, "issue_number")
    assert rows[1]["component_pred"] == "charts_media"
    assert rows[1]["route"] is rows[1]["final_component"] is None
    assert rows[2]["route"] == "llm"
    assert rows[2]["prompt_version"] == health["prompt_version"]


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
    assert stats["n_ground_truth_checked"] == 1
    assert stats["n_scorable_component"] == stats["n_scorable_misfiled"] == 1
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
        final_component="charts_media", route="tfidf_quota_fallback",
        fetched_at="2026-11-01T00:00:00Z",
    )
    shadow_store.upsert_ground_truth(1, component="charts_media", misfiled=True)
    run = shadow_store.start_run()
    shadow_store.finish_run(run, n_seen=1, n_new=1, n_predicted=1, n_quota_fallback=1, error="quota")
    report.main(path)
    rendered = path.read_text(encoding="utf-8")
    assert rendered.splitlines()[0] == "Shadow mode: 1 issue đã dự đoán"
    assert "2026-11-01T00:00:00+00:00" in rendered
    assert "100.0% (n=1)" in rendered
    assert "0.0% (n=1)" in rendered
    assert "Agreement của `final_component` đạt 100.0% (n=1)" in rendered
    assert "`tfidf_quota_fallback` (1)" in rendered
    assert "quota |" in rendered
    shadow_store.init_db().dispose()


def test_shadow_report_stdout_does_not_write_file(db, tmp_path, capsys):
    from shadow_report import main

    path = tmp_path / "read-only" / "shadow_mode.md"
    main(path, stdout=True)
    assert capsys.readouterr().out.startswith("Shadow mode: 0 issue đã dự đoán")
    assert not path.parent.exists()
