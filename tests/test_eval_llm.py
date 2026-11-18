import csv
import json
from unittest.mock import Mock

import pandas as pd
import pytest
from sklearn.metrics import accuracy_score, f1_score

import config
import llm_classifier as llm
from test_llm_classifier import response


def test_stratified_dev_sample_is_stable_and_excludes_test():
    from eval_llm import select_issues

    a, b = config.GROUP_NAMES[:2]
    dataset = pd.DataFrame([
        {"number": i, "component": a if i < 9 else b, "split": "dev" if i < 11 else "test"}
        for i in range(1, 13)
    ] + [{"number": 15, "component": "multi", "split": "dev"}])
    sample = select_issues(dataset, "dev", limit=5)
    assert sample == select_issues(dataset.iloc[::-1], "dev", limit=5)
    assert len(sample) == 5
    assert {item["component"] for item in sample} == {a, b}
    assert all(item["number"] < 11 for item in sample)


def test_metrics_include_errors_and_exclude_cache_latency():
    from eval_llm import summarize

    a, b = config.GROUP_NAMES[:2]
    sentinel = "no_prediction"
    rows = [
        {"component": a, "llm_component": a, "needs_human": False, "misfiled": True, "llm_misfiled": True},
        {"component": b, "llm_component": a, "needs_human": True, "misfiled": False, "llm_misfiled": True},
        {"component": b, "llm_component": None, "needs_human": True, "misfiled": True, "llm_misfiled": None},
    ]
    calls = [
        {"latency_ms": 10, "prompt_tokens": 7, "completion_tokens": 1},
        {"latency_ms": 20, "prompt_tokens": 8, "completion_tokens": 2},
    ]
    report = summarize(rows, calls)
    assert report["test_accuracy"] == accuracy_score([a, b, b], [a, a, sentinel])
    assert report["test_macro_f1"] == f1_score(
        [a, b, b], [a, a, sentinel], labels=config.GROUP_NAMES, average="macro", zero_division=0,
    )
    assert report["confusion_matrix"][1][-1] == 1
    assert report["coverage"] == pytest.approx(1 / 3)
    assert report["confident_macro_f1"] == pytest.approx(1 / len(config.GROUP_NAMES))
    assert report["latency_p50_ms"] == 15
    assert report["latency_p95_ms"] == pytest.approx(19.5)
    assert report["prompt_tokens"] == 15
    assert report["completion_tokens"] == 3
    assert report["n_errors"] == 1
    assert report["misfiled"] == {
        "n_test": 3, "n_positive": 2, "n_no_prediction": 1,
        "precision": 0.5, "recall": 0.5, "f1": 0.5,
    }


@pytest.fixture
def offline_run(monkeypatch, tmp_path):
    from eval_llm import main

    a = config.GROUP_NAMES[0]
    dataset = tmp_path / "dataset.parquet"
    records = [
        {"number": i, "split": split, "component": a, "text_component": f"Issue {i}",
         "url": f"https://github.com/streamlit/streamlit/issues/{i}", "title": f"Issue {i}",
         "template_label": "bug", "target": "enhancement", "misfiled": True}
        for i, split in [(1, "test"), (2, "test"), *((i, "dev") for i in range(3, 11))]
    ]
    pd.DataFrame(records).to_parquet(dataset)
    monkeypatch.setattr(llm, "load_dotenv", Mock())
    monkeypatch.setenv("GROQ_API_KEY", "offline-test-key")
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    post = Mock()
    monkeypatch.setattr(llm.requests, "post", post)
    reports = tmp_path / "fixture-output"

    def run(*args):
        return main(list(args), dataset_path=dataset, reports_dir=reports)

    success = response(json.dumps({
        "component": a, "form_type_guess": "enhancement", "confidence": 0.9, "reason": "Feature",
    }), headers={"x-ratelimit-limit-requests": "1000"})
    quota = response(status=429, headers={"Retry-After": "121", "x-ratelimit-remaining-requests": "0"},
                     usage={"prompt_tokens": 0, "completion_tokens": 0})
    return run, post, success, quota, reports


def test_test_lock_resume_rejects_other_configuration_and_completed_runs(offline_run):
    run, post, success, quota, reports = offline_run
    post.side_effect = [success, quota, success]
    result_path = reports / "results_llm_test.json"
    prefixes = ("--split", "test")
    assert run(*prefixes) == 2
    partial = json.loads(result_path.read_text(encoding="utf-8"))
    assert partial["complete"] is False
    assert partial["n_completed"] == 1
    assert partial["rate_limit_headers"] == {"x-ratelimit-remaining-requests": "0"}
    assert not (reports / "llm_test_predictions.csv").exists()
    assert run(*prefixes, "--model", "other") == 1
    assert post.call_count == 2
    assert run(*prefixes) == 0
    assert post.call_count == 3
    assert "Issue 2" in post.call_args.kwargs["json"]["messages"][1]["content"]
    final = json.loads(result_path.read_text(encoding="utf-8"))
    assert final["complete"] is True
    assert final["n_completed"] == final["n_test"] == 2
    assert final["prompt_tokens"] == 84
    assert final["misfiled"]["n_positive"] == 2
    assert final["rate_limit_headers"] == {"x-ratelimit-limit-requests": "1000"}
    with (reports / "llm_test_predictions.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["number"] for row in rows] == ["1", "2"]
    assert rows[0]["llm_misfiled"] == "True"
    assert json.loads((reports / "llm_test_lock.json").read_text(encoding="utf-8"))["complete"] is True
    assert run(*prefixes) == 1
    assert post.call_count == 3


def test_dev_quota_writes_partial_report_without_test_lock(offline_run):
    run, post, success, quota, reports = offline_run
    post.side_effect = [success, quota, response(status=422)]
    args = ("--split", "dev", "--limit", "2")
    assert run(*args) == 2
    path = reports / "llm_dev_runs" / "component_v1__openai_gpt-oss-20b__n2.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["n_completed"] == 1
    assert report["complete"] is False
    with path.with_suffix(".csv").open(encoding="utf-8", newline="") as handle:
        partial = list(csv.DictReader(handle))
    assert len(partial) == 1
    assert partial[0]["status"] == "ok"

    assert run(*args) == 0
    with path.with_suffix(".csv").open(encoding="utf-8", newline="") as handle:
        completed = list(csv.DictReader(handle))
    assert completed[:1] == partial
    assert completed[1]["status"] == "error"
    assert completed[1]["llm_component"] == ""
    assert not (reports / "llm_test_lock.json").exists()


def test_dev_seed_selects_reproducible_samples_and_exports_csv(offline_run):
    run, post, success, _, reports = offline_run
    post.return_value = success
    args = ("--split", "dev", "--limit", "3")
    old_stem = "component_v1__openai_gpt-oss-20b__n3"

    def run_sample(seed_args, stem):
        assert run(*args, *seed_args) == 0
        path = reports / "llm_dev_runs" / stem
        assert path.with_suffix(".json").is_file()
        with path.with_suffix(".csv").open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            assert reader.fieldnames == [
                "number", "component", "llm_component", "confidence", "needs_human",
                "form_type_guess", "template_label", "target", "misfiled", "llm_misfiled", "status",
            ]
            rows = list(reader)
        assert len(rows) == 3
        assert all(row["status"] == "ok" and row["llm_component"] == row["component"] for row in rows)
        return [row["number"] for row in rows]

    default_sample = run_sample((), old_stem)
    sample = run_sample(("--seed", "7"), old_stem + "__seed7")
    assert set(sample) != set(default_sample)
    assert sample == run_sample(("--seed", "7"), old_stem + "__seed7")
    assert not (reports / "llm_test_lock.json").exists()


def test_quota_before_first_prediction_can_be_resumed(offline_run):
    run, post, success, quota, reports = offline_run
    post.side_effect = [quota, success]
    args = ("--split", "dev", "--limit", "1")
    path = reports / "llm_dev_runs" / "component_v1__openai_gpt-oss-20b__n1.json"
    assert run(*args) == 2
    partial = json.loads(path.read_text(encoding="utf-8"))
    assert partial["n_completed"] == 0
    assert partial["macro_f1"] is None
    assert run(*args) == 0
    assert json.loads(path.read_text(encoding="utf-8"))["n_completed"] == 1


def test_eval_excludes_existing_cache_hits_from_http_metrics(offline_run):
    run, post, success, _, reports = offline_run
    post.side_effect = [success, success]
    llm.LLMClassifier().classify({"number": 1, "text_component": "Issue 1"})
    assert run("--split", "test") == 0
    report = json.loads((reports / "results_llm_test.json").read_text(encoding="utf-8"))
    assert report["n_completed"] == 2
    assert report["n_api_calls"] == 1
    assert report["prompt_tokens"] == 42
    assert report["latency_p50_ms"] == report["latency_p95_ms"]


def test_test_resume_reuses_predictions_if_csv_publish_failed(offline_run, monkeypatch):
    import eval_llm

    run, post, success, _, reports = offline_run
    post.side_effect = [response(status=422), success]
    atomic_text = eval_llm._atomic_text

    def fail_csv(path):
        if path.name == "llm_test_predictions.csv":
            raise PermissionError("CSV is in use")
        return atomic_text(path)

    with monkeypatch.context() as scoped:
        scoped.setattr(eval_llm, "_atomic_text", fail_csv)
        assert run("--split", "test") == 1
    assert run("--split", "test") == 0
    assert post.call_count == 2
    report = json.loads((reports / "results_llm_test.json").read_text(encoding="utf-8"))
    assert report["n_errors"] == 1


def test_test_keeps_lock_incomplete_when_credentials_fail(offline_run):
    run, post, success, _, reports = offline_run
    post.side_effect = [response(status=401), success, success]
    assert run("--split", "test") == 1
    assert post.call_count == 1
    lock_path = reports / "llm_test_lock.json"
    assert json.loads(lock_path.read_text(encoding="utf-8"))["complete"] is False
    assert run("--split", "test") == 0
    assert post.call_count == 3
    assert json.loads(lock_path.read_text(encoding="utf-8"))["complete"] is True


def test_resume_preserves_http_usage_after_an_interruption(offline_run):
    run, post, success, _, reports = offline_run
    args = ("--split", "test")
    post.side_effect = [success, RuntimeError("interrupted"), success]
    with pytest.raises(RuntimeError, match="interrupted"):
        run(*args)
    assert run(*args) == 0
    report = json.loads((reports / "results_llm_test.json").read_text(encoding="utf-8"))
    assert report["n_api_calls"] == 2
    assert report["prompt_tokens"] == 84


def test_second_test_run_cannot_start_while_first_is_active(offline_run):
    run, post, success, _, _ = offline_run
    args = ("--split", "test")

    def serve(*args_to_post, **kwargs_to_post):
        if post.call_count == 1:
            assert run(*args) == 1
        return success

    post.side_effect = serve
    assert run(*args) == 0
    assert post.call_count == 2
