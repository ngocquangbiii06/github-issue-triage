import os
from importlib import import_module
from runpy import run_path
from unittest.mock import Mock

import joblib
import pandas as pd
import pytest
from dotenv import load_dotenv as real_load_dotenv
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
    if mode == "missing_model":
        monkeypatch.setattr(predictor, "DATASET_PATH", tmp_path / "missing.parquet")
    else:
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


def _write_synthetic_dataset(path):
    rows = []
    samples = {
        "data_display": "st.dataframe table column_config metric formatting issue",
        "charts_media": "st.plotly_chart altair image video chart rendering blank",
        "runtime_state": "st.session_state cache fragment rerun callback state bug",
    }
    for component, text in samples.items():
        for idx in range(6):
            rows.append({"split": "dev", "text_component": f"{text} case {idx}", "component": component})
        rows.append({"split": "test", "text_component": f"{text} test", "component": component})
    rows.extend([
        {"split": "dev", "text_component": "uncategorized misc issue", "component": "other"},
        {"split": "dev", "text_component": "multiple labels issue", "component": "multi"},
    ])
    pd.DataFrame(rows).to_parquet(path, index=False)
    return path


def test_ensure_tfidf_model_builds_skips_and_handles_missing_dataset(tmp_path, caplog):
    ensure = import_module("ensure_tfidf_model")
    dataset_path = _write_synthetic_dataset(tmp_path / "issues.parquet")
    model_path = tmp_path / "models" / "tfidf_component.joblib"

    missing = ensure.ensure_tfidf_model(model_path=model_path, dataset_path=tmp_path / "absent.parquet")
    assert missing is None
    assert not model_path.exists()
    assert caplog.records

    built = ensure.ensure_tfidf_model(model_path=model_path, dataset_path=dataset_path)
    assert built == model_path
    assert model_path.is_file()
    assert list(model_path.parent.glob("*.joblib.tmp")) == []
    pipeline = joblib.load(model_path)
    proba = pipeline.predict_proba(["st.dataframe column_config table"])[0]
    assert set(pipeline.classes_) == {"data_display", "charts_media", "runtime_state"}
    assert abs(sum(proba) - 1.0) < 1e-6

    sentinel = b"existing-model-sentinel"
    model_path.write_bytes(sentinel)
    skipped = ensure.ensure_tfidf_model(model_path=model_path, dataset_path=dataset_path)
    assert skipped == model_path
    assert model_path.read_bytes() == sentinel

    rebuilt = ensure.ensure_tfidf_model(model_path=model_path, dataset_path=dataset_path, force=True)
    assert rebuilt == model_path
    assert model_path.read_bytes() != sentinel
    reloaded = joblib.load(model_path)
    assert hasattr(reloaded, "predict_proba")


def test_ensure_tfidf_model_rejects_empty_dev_and_cli_exits_on_missing_dataset(tmp_path, monkeypatch):
    ensure = import_module("ensure_tfidf_model")
    empty_dev = tmp_path / "empty_dev.parquet"
    pd.DataFrame([
        {"split": "test", "text_component": "dataframe bug", "component": "data_display"},
        {"split": "dev", "text_component": "misc bug", "component": "other"},
    ]).to_parquet(empty_dev, index=False)

    with pytest.raises(ValueError, match="dev split"):
        ensure.ensure_tfidf_model(model_path=tmp_path / "m.joblib", dataset_path=empty_dev)

    with pytest.raises(SystemExit) as exc_info:
        ensure.main(["--model-path", str(tmp_path / "m.joblib"), "--dataset-path", str(tmp_path / "none.parquet")])
    assert exc_info.value.code not in (0, None)

    dataset_path = _write_synthetic_dataset(tmp_path / "cli_issues.parquet")
    cli_model = tmp_path / "cli_models" / "tfidf.joblib"
    assert ensure.main(["--model-path", str(cli_model), "--dataset-path", str(dataset_path)]) == cli_model
    assert cli_model.is_file()

    failed_model = tmp_path / "failed_models" / "tfidf.joblib"
    monkeypatch.setattr(ensure.joblib, "dump", Mock(side_effect=RuntimeError("disk full")))
    with pytest.raises(RuntimeError, match="disk full"):
        ensure.ensure_tfidf_model(model_path=failed_model, dataset_path=dataset_path)
    assert not failed_model.exists()
    assert list(failed_model.parent.glob("*.joblib.tmp")) == []


def test_lifespan_auto_builds_tfidf_model_when_missing_and_dataset_exists(db, tmp_path, monkeypatch):
    predictor = import_module("predictor_api")
    dataset_path = _write_synthetic_dataset(tmp_path / "issues.parquet")
    model_path = tmp_path / "built" / "tfidf_component.joblib"
    prompt = tmp_path / "component_v2.md"
    prompt.write_text("fixture prompt", encoding="utf-8")
    monkeypatch.setenv("PREDICTOR_TOKEN", "")
    monkeypatch.setattr(predictor.shadow_config, "SHADOW_PROMPT_PATH", prompt)
    monkeypatch.setattr(predictor, "TFIDF_MODEL_PATH", model_path)
    monkeypatch.setattr(predictor, "DATASET_PATH", dataset_path)

    with TestClient(predictor.app) as client:
        health = client.get("/health").json()
        assert health["tfidf_loaded"] is True
        assert model_path.is_file()
        assert len(health["config_hash"]) == 64

        response = client.post("/predict", json={
            "title": "st.dataframe column_config table formatting issue",
            "policy": "tfidf_only",
        })
        assert response.status_code == 200
        body = response.json()
        assert body["route"] == "tfidf"
        assert body["final_component"] == "data_display"
    shadow_store.init_db().dispose()


def test_predict_hybrid_routes_high_and_low_confidence(api):
    client, llm_factory, model_loader = api
    predict_proba = model_loader.return_value.predict_proba

    predict_proba.return_value = [[0.7, 0.2, 0.1]]
    high = client.post("/predict", json={
        "title": "st.dataframe column_config formatting",
        "body": "### Summary\nTable formatting issue",
        "policy": "hybrid",
    })
    assert high.status_code == 200
    assert high.json() == {
        "final_component": "data_display",
        "route": "tfidf",
        "tfidf_component": "data_display",
        "tfidf_proba": 0.7,
        "llm_component": None,
        "confidence": 0.7,
        "is_misfiled": None,
        "needs_human": False,
        "quota_or_key_fallback": False,
        "latency_ms": high.json()["latency_ms"],
    }
    assert high.json()["latency_ms"] >= 0
    llm_factory.assert_not_called()

    predict_proba.return_value = [[0.5, 0.3, 0.2]]
    boundary = client.post("/predict", json={"title": "Exact threshold match", "policy": "hybrid"})
    assert boundary.status_code == 200
    assert boundary.json()["route"] == "tfidf"
    assert boundary.json()["final_component"] == "data_display"
    llm_factory.assert_not_called()

    predict_proba.return_value = [[0.3, 0.45, 0.25]]
    payload = {
        "title": "Chart is blank",
        "body": "### Summary\nChart is blank\n\n### Steps To Reproduce\nRun app",
        "policy": "hybrid",
    }
    low_first = client.post("/predict", json=payload)
    low_second = client.post("/predict", json=payload)
    assert low_first.status_code == 200
    assert low_second.status_code == 200
    body = low_first.json()
    assert body == {
        "final_component": "charts_media",
        "route": "llm",
        "tfidf_component": "charts_media",
        "tfidf_proba": 0.45,
        "llm_component": "charts_media",
        "confidence": 0.9,
        "is_misfiled": True,
        "needs_human": False,
        "quota_or_key_fallback": False,
        "latency_ms": body["latency_ms"],
    }
    assert body["latency_ms"] >= 0
    calls = llm_factory.return_value.classify.call_args_list
    assert len(calls) == 2
    first_issue = calls[0].args[0]
    second_issue = calls[1].args[0]
    assert type(first_issue["number"]) is int
    assert first_issue["number"] >= 1_000_000_000
    assert first_issue["number"] == second_issue["number"]
    assert first_issue["template_label"] == "bug"


def test_predict_tfidf_only_and_llm_all_policies(api):
    client, llm_factory, model_loader = api
    predict_proba = model_loader.return_value.predict_proba

    predict_proba.return_value = [[0.3, 0.45, 0.25]]
    tfidf_only = client.post("/predict", json={
        "title": "Ambiguous widget issue",
        "policy": "tfidf_only",
    })
    assert tfidf_only.status_code == 200
    assert tfidf_only.json()["route"] == "tfidf"
    assert tfidf_only.json()["final_component"] == "charts_media"
    assert tfidf_only.json()["llm_component"] is None
    assert tfidf_only.json()["quota_or_key_fallback"] is False
    llm_factory.assert_not_called()

    predict_proba.return_value = [[0.9, 0.05, 0.05]]
    llm_all = client.post("/predict", json={
        "title": "st.dataframe column_config formatting",
        "body": "### Why?\nFeature request",
        "policy": "llm_all",
    })
    assert llm_all.status_code == 200
    body = llm_all.json()
    assert body["route"] == "llm"
    assert body["final_component"] == "charts_media"
    assert body["llm_component"] == "charts_media"
    assert body["tfidf_component"] == "data_display"
    assert body["tfidf_proba"] == 0.9
    assert body["is_misfiled"] is True
    assert llm_factory.return_value.classify.call_count == 1
    assert llm_factory.return_value.classify.call_args.args[0]["template_label"] == "enhancement"


@pytest.mark.parametrize("failure_kind", ["missing_key", "quota", "error_status"])
@pytest.mark.parametrize("policy", ["hybrid", "llm_all"])
def test_predict_graceful_fallback_when_llm_unavailable(api, failure_kind, policy):
    client, llm_factory, model_loader = api
    model_loader.return_value.predict_proba.return_value = [[0.3, 0.45, 0.25]]
    if failure_kind == "missing_key":
        llm_factory.side_effect = MissingAPIKey("Missing GROQ_API_KEY")
    elif failure_kind == "quota":
        llm_factory.return_value.classify.side_effect = QuotaExhausted("quota")
    else:
        llm_factory.return_value.classify.return_value = {
            "status": "error", "error": "transport_error", "needs_human": True,
        }

    response = client.post("/predict", json={
        "title": "Chart is blank",
        "body": "### Steps To Reproduce\nOpen page",
        "policy": policy,
    })
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "final_component": "charts_media",
        "route": "tfidf_fallback",
        "tfidf_component": "charts_media",
        "tfidf_proba": 0.45,
        "llm_component": None,
        "confidence": 0.45,
        "is_misfiled": None,
        "needs_human": False,
        "quota_or_key_fallback": True,
        "latency_ms": body["latency_ms"],
    }
    assert body["latency_ms"] >= 0


def test_predict_needs_human_sets_final_component_none_and_preserves_llm_component(api):
    client, llm_factory, _ = api
    llm_factory.return_value.classify.return_value = {**successful_prediction(), "needs_human": True}
    response = client.post("/predict", json={"title": "Unclear issue", "body": None, "policy": "hybrid"})
    assert response.status_code == 200
    body = response.json()
    assert body["route"] == "llm"
    assert body["final_component"] is None
    assert body["llm_component"] == "charts_media"
    assert body["needs_human"] is True
    assert body["is_misfiled"] is None
    assert body["quota_or_key_fallback"] is False


@pytest.mark.parametrize("api", ["missing_model"], indirect=True)
def test_predict_returns_503_when_no_model_can_serve(api):
    client, llm_factory, _ = api
    assert client.post("/predict", json={"title": "Some issue", "policy": "tfidf_only"}).status_code == 503

    llm_factory.side_effect = MissingAPIKey("Missing GROQ_API_KEY")
    assert client.post("/predict", json={"title": "Some issue", "policy": "hybrid"}).status_code == 503
    assert client.post("/predict", json={"title": "Some issue", "policy": "llm_all"}).status_code == 503

    llm_factory.side_effect = None
    ok_llm = client.post("/predict", json={"title": "Some issue", "policy": "hybrid"})
    assert ok_llm.status_code == 200
    assert ok_llm.json()["route"] == "llm"
    assert ok_llm.json()["tfidf_component"] is None
    assert ok_llm.json()["tfidf_proba"] is None

    llm_factory.return_value.classify.side_effect = QuotaExhausted("quota")
    assert client.post("/predict", json={"title": "Some issue", "policy": "hybrid"}).status_code == 503

    llm_factory.return_value.classify.side_effect = None
    llm_factory.return_value.classify.return_value = {"status": "error", "error": "server_error"}
    assert client.post("/predict", json={"title": "Some issue", "policy": "llm_all"}).status_code == 503


@pytest.mark.parametrize("payload", [
    {"title": ""},
    {"title": "   \t\n  "},
    {"title": "x" * 501},
    {"title": "Valid title", "body": "y" * 20_001},
    {"title": "Valid title", "policy": "off"},
    {"title": "Valid title", "unexpected": True},
])
def test_predict_enforces_input_bounds_and_schema(api, payload):
    client, _, _ = api
    assert client.post("/predict", json=payload).status_code == 422


@pytest.mark.parametrize("api", ["token"], indirect=True)
def test_predict_enforces_predictor_token(api):
    client, _, _ = api
    payload = {"title": "Chart is blank", "policy": "tfidf_only"}
    assert client.post("/predict", json=payload).status_code == 401
    assert client.post("/predict", json=payload, headers={"X-Predictor-Token": "wrong"}).status_code == 401
    assert client.post("/predict", json=payload, headers={"X-Predictor-Token": "fixture-token"}).status_code == 200


def test_openapi_schema_includes_predict_examples_and_security_scheme(api):
    client, _, _ = api
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "GitHub Issue Triage Predictor API"
    assert schema["info"]["version"] == "0.1.0"
    assert schema["info"]["description"]

    predict_op = schema["paths"]["/predict"]["post"]
    assert predict_op["security"]
    request_schema = schema["components"]["schemas"]["PredictRequest"]
    assert len(request_schema.get("examples", [])) >= 2

    schemes = schema["components"]["securitySchemes"]
    assert any(
        scheme.get("type") == "apiKey"
        and scheme.get("in") == "header"
        and scheme.get("name") == "X-Predictor-Token"
        for scheme in schemes.values()
    )


def test_predict_never_mutates_shadow_store(api):
    client, llm_factory, model_loader = api
    predict_proba = model_loader.return_value.predict_proba

    predict_proba.return_value = [[0.8, 0.1, 0.1]]
    assert client.post("/predict", json={"title": "Dataframe bug", "policy": "hybrid"}).status_code == 200
    assert client.post("/predict", json={"title": "Dataframe bug", "policy": "llm_all"}).status_code == 200

    predict_proba.return_value = [[0.3, 0.45, 0.25]]
    assert client.post("/predict", json={"title": "Chart bug", "policy": "hybrid"}).status_code == 200
    assert client.post("/predict", json={"title": "Chart bug", "policy": "tfidf_only"}).status_code == 200

    llm_factory.return_value.classify.side_effect = QuotaExhausted("quota")
    fallback = client.post("/predict", json={"title": "Fallback bug", "policy": "hybrid"})
    assert fallback.status_code == 200
    assert fallback.json()["route"] == "tfidf_fallback"

    assert rows_for(shadow_store.predictions, "issue_number") == {}
    assert rows_for(shadow_store.runs, "run_id") == {}
    assert rows_for(shadow_store.ground_truth, "issue_number") == {}


def test_serving_tfidf_model_paths_are_separate_from_frozen_benchmark():
    ensure = import_module("ensure_tfidf_model")
    predictor = import_module("predictor_api")
    assert ensure.DEFAULT_MODEL_PATH.name == "tfidf_serving.joblib"
    assert predictor.TFIDF_MODEL_PATH.name == "tfidf_serving.joblib"
    assert ensure.DEFAULT_MODEL_PATH == predictor.TFIDF_MODEL_PATH


def test_lifespan_loads_dotenv_token_before_first_request_and_freezes_it(db, tmp_path, monkeypatch):
    predictor = import_module("predictor_api")
    monkeypatch.setenv("PREDICTOR_TOKEN", "")
    monkeypatch.delenv("PREDICTOR_TOKEN")

    env_file = tmp_path / ".env"
    env_file.write_text("PREDICTOR_TOKEN=dotenv-secret\n", encoding="utf-8")
    monkeypatch.setattr(predictor, "load_dotenv", lambda: real_load_dotenv(dotenv_path=env_file))

    prompt = tmp_path / "component_v2.md"
    prompt.write_text("fixture prompt", encoding="utf-8")
    monkeypatch.setattr(predictor.shadow_config, "SHADOW_PROMPT_PATH", prompt)
    model_path = tmp_path / "tfidf_serving.joblib"
    model_path.touch()
    monkeypatch.setattr(predictor, "TFIDF_MODEL_PATH", model_path)

    tfidf = Mock(classes_=["data_display", "charts_media", "runtime_state"])
    tfidf.predict_proba.return_value = [[0.8, 0.1, 0.1]]
    monkeypatch.setattr(predictor.joblib, "load", Mock(return_value=tfidf))

    classifier = Mock()
    classifier.classify.return_value = successful_prediction()

    def mutating_llm_factory(**_kwargs):
        os.environ["PREDICTOR_TOKEN"] = "mutated-by-llm"
        return classifier

    monkeypatch.setattr(predictor, "LLMClassifier", Mock(side_effect=mutating_llm_factory))

    with TestClient(predictor.app) as client:
        assert predictor.app.state.predictor_token == "dotenv-secret"
        tfidf_payload = {"title": "st.dataframe formatting bug", "policy": "tfidf_only"}
        assert client.post("/predict", json=tfidf_payload).status_code == 401
        assert client.post("/predict", json=tfidf_payload, headers={"X-Predictor-Token": "wrong"}).status_code == 401
        assert client.post(
            "/predict", json=tfidf_payload, headers={"X-Predictor-Token": "dotenv-secret"},
        ).status_code == 200

        llm_resp = client.post(
            "/predict",
            json={"title": "Chart is blank", "policy": "llm_all"},
            headers={"X-Predictor-Token": "dotenv-secret"},
        )
        assert llm_resp.status_code == 200
        assert os.environ["PREDICTOR_TOKEN"] == "mutated-by-llm"
        assert predictor.app.state.predictor_token == "dotenv-secret"
        assert client.post(
            "/predict", json=tfidf_payload, headers={"X-Predictor-Token": "mutated-by-llm"},
        ).status_code == 401
        assert client.post(
            "/predict", json=tfidf_payload, headers={"X-Predictor-Token": "dotenv-secret"},
        ).status_code == 200

    # Also verify empty startup token cannot be flipped on mid-lifespan by lazy LLMClassifier.
    monkeypatch.setenv("PREDICTOR_TOKEN", "")
    with TestClient(predictor.app) as open_client:
        assert predictor.app.state.predictor_token == ""
        assert open_client.post("/predict", json={"title": "Chart is blank", "policy": "llm_all"}).status_code == 200
        assert os.environ["PREDICTOR_TOKEN"] == "mutated-by-llm"
        assert open_client.post("/predict", json={"title": "Dataframe bug", "policy": "tfidf_only"}).status_code == 200
    shadow_store.init_db().dispose()


def test_predict_uses_disjoint_llm_cache_dir_from_shadow_run(api):
    client, llm_factory, model_loader = api
    predictor = import_module("predictor_api")
    model_loader.return_value.predict_proba.return_value = [[0.3, 0.45, 0.25]]
    expected_model = client.get("/health").json()["model"]
    expected_prompt = predictor.shadow_config.SHADOW_PROMPT_PATH

    predict_resp = client.post("/predict", json={"title": "Chart is blank", "policy": "hybrid"})
    assert predict_resp.status_code == 200
    assert predict_resp.json()["route"] == "llm"

    assert post_run(client, issue(1))["n_predicted"] == 1

    assert len(llm_factory.call_args_list) == 2
    predict_call, shadow_call = llm_factory.call_args_list
    assert predict_call.kwargs == {
        "prompt_path": expected_prompt,
        "model": expected_model,
        "cache_dir": predictor.config.CACHE_DIR / "predict",
    }
    assert shadow_call.kwargs == {
        "prompt_path": expected_prompt,
        "model": expected_model,
    }
    assert "cache_dir" not in shadow_call.kwargs


def test_root_redirects_to_docs_and_openapi_documents_predict_ux(api):
    client, _, _ = api
    redirect = client.get("/", follow_redirects=False)
    assert redirect.status_code == 307
    assert redirect.headers["location"] == "/docs"

    schema = client.get("/openapi.json").json()
    assert "/" not in schema["paths"]
    assert [tag["name"] for tag in schema.get("tags", [])] == [
        "predict",
        "ops",
        "shadow (n8n internal)",
    ]
    assert schema["paths"]["/health"]["get"]["tags"] == ["ops"]
    for path, method in (
        ("/shadow/run", "post"),
        ("/shadow/pending_ground_truth", "get"),
        ("/shadow/ground_truth", "post"),
        ("/shadow/stats", "get"),
    ):
        assert schema["paths"][path][method]["tags"] == ["shadow (n8n internal)"]

    predict_op = schema["paths"]["/predict"]["post"]
    assert predict_op["tags"] == ["predict"]
    assert "401" in predict_op["responses"]
    assert "503" in predict_op["responses"]
    assert "tfidf_unavailable" in predict_op["responses"]["503"]["content"]["application/json"]["examples"]
    assert "both_unavailable" in predict_op["responses"]["503"]["content"]["application/json"]["examples"]

    body_examples = predict_op["requestBody"]["content"]["application/json"]["examples"]
    assert set(body_examples) == {"bug_tfidf", "ambiguous_hybrid", "llm_all_or_fallback"}
    for example in body_examples.values():
        assert example.get("summary")
        assert "title" in example.get("value", {})

    response_props = schema["components"]["schemas"]["PredictResponse"]["properties"]
    expected_fields = {
        "final_component",
        "route",
        "tfidf_component",
        "tfidf_proba",
        "llm_component",
        "confidence",
        "is_misfiled",
        "needs_human",
        "quota_or_key_fallback",
        "latency_ms",
    }
    assert set(response_props) == expected_fields
    for field_name in expected_fields:
        assert response_props[field_name].get("description"), f"Missing description on {field_name}"
