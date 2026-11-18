import csv
import json
from hashlib import sha256

import pandas as pd
import pytest

import config


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def write_predictions(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def artifacts(tmp_path):
    a, b = config.GROUP_NAMES[:2]
    root = tmp_path
    tmp_path = root / "reports"
    tmp_path.mkdir()
    files = {
        "issues_parquet_sha256": root / "data/processed/issues.parquet",
        "model_sha256": root / "models/tfidf_component.joblib",
        "prompt_file_sha256": root / "prompts/component_v2.md",
    }
    for file in files.values():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"fixture contents")
    pd.DataFrame({"split": ["dev", "dev", "test", "test"],
                  "component": [a, a, a, b]}).to_parquet(files["issues_parquet_sha256"])
    hashes = {key: sha256(file.read_bytes()).hexdigest() for key, file in files.items()}
    model, rendered_hash = "openai/gpt-oss-20b", "f" * 64
    write_json(tmp_path / "frozen_test_config.json", {
        "data": {"issues_parquet_sha256": hashes["issues_parquet_sha256"]},
        "tfidf": {"model_sha256": hashes["model_sha256"]},
        "llm": {"prompt_file_sha256": hashes["prompt_file_sha256"],
                "rendered_prompt_hash": rendered_hash, "model": model},
    })
    write_json(tmp_path / "llm_test_lock.json", {"prompt_hash": rendered_hash, "model": model, "complete": True})
    common = [{"number": i, "component": label, "title": f"Title {i} | Literal",
               "url": f"https://github.com/streamlit/streamlit/issues/{i}"}
              for i, label in [(1, a), (2, b)]]
    llm = {
        "complete": True, "n_test": 2, "model": model, "prompt_hash": rendered_hash,
        "test_macro_f1": 0.0, "test_accuracy": 0.0, "needs_human_rate": 0.5,
        "confident_macro_f1": 0.1, "coverage": 0.5, "latency_p50_ms": 50,
        "latency_p95_ms": 70, "prompt_tokens": 1_000_000, "completion_tokens": 1_000_000,
        "cost_usd": 0, "labels": [a, b], "confusion_columns": [a, b, "no_prediction"],
        "confusion_matrix": [[0, 1, 0], [1, 0, 0]],
        "misfiled": {"n_test": 2, "n_positive": 1, "precision": 0.5, "recall": 1, "f1": 0.66},
    }
    baseline = {
        "n_test": 2, "labels": [a, b],
        "results": {
            "majority": {"test_macro_f1": 1 / 3, "test_accuracy": 0.5, "latency_ms_per_issue": 1.1},
            "tfidf": {"test_macro_f1": 1 / 3, "test_accuracy": 0.5, "latency_ms_per_issue": 2.1,
                      "confusion_matrix": [[1, 0], [1, 0]]},
        },
    }
    write_json(tmp_path / "results_llm_test.json", llm)
    write_json(tmp_path / "results_component_baseline.json", baseline)
    write_json(tmp_path / "results_misfiled_baseline.json", {
        "n_test": 4, "n_test_positive": 2, "results": {"tfidf": {"precision": 1, "recall": 1, "f1": 1}},
    })
    write_predictions(tmp_path / "llm_test_predictions.csv", [
        {**row, "llm_component": pred, "confidence": 0.85, "reason": "Header\ncontains | literal"}
        for row, pred in zip(common, (b, a))
    ])
    uid_path = tmp_path / "component_baseline_test_predictions.csv"
    baseline_rows = [{**row, "pred": a} for row in reversed(common)]
    write_predictions(uid_path, baseline_rows)
    return tmp_path, llm, baseline_rows


def test_comparison_reports_cost_coverage_and_distinct_misfiled_cohorts(artifacts):
    from compare import _estimated_cost, main

    reports, llm, _ = artifacts
    assert main(reports) == 0
    content = (reports / "comparison.md").read_text(encoding="utf-8")
    assert "$0.375000" in content
    assert "50.0%" in content
    assert "4 | 2" in content
    assert "2 | 1" in content
    assert "Tập đánh giá misfiled khác nhau" in content
    assert "chưa đo" in content
    assert _estimated_cost({**llm, "model": "unknown-model"}) == "chưa có giá"


def test_error_analysis_joins_by_issue_and_renders_only_facts(artifacts):
    from error_analysis import main

    reports, _, _ = artifacts
    assert main(reports) == 0
    text = (reports / "error_analysis.md").read_text(encoding="utf-8")
    all_errors, shared_errors = text.split("## Cả hai mô hình cùng sai")
    assert "no_prediction" in all_errors
    assert "issues/1" in all_errors and "issues/2" in all_errors
    assert "issues/1" not in shared_errors and "issues/2" in shared_errors
    assert r"Header contains \| literal" in all_errors
    assert shared_errors.endswith("## Nhận xét (người review viết)\n")


def test_reports_reject_different_issue_ids_with_same_count(artifacts):
    from compare import main as compare
    from error_analysis import main as analyze

    reports, _, rows = artifacts
    rows[0]["number"] = 999
    write_predictions(reports / "component_baseline_test_predictions.csv", rows)
    assert compare(reports) == analyze(reports) == 1
    assert not (reports / "comparison.md").exists()
    assert not (reports / "error_analysis.md").exists()


def test_reports_reject_csv_metrics_that_disagree_with_json(artifacts, capsys):
    from compare import main as compare
    from error_analysis import main as analyze

    reports, _, rows = artifacts
    rows[0]["pred"] = rows[0]["component"]
    write_predictions(reports / "component_baseline_test_predictions.csv", rows)
    assert compare(reports) == analyze(reports) == 1
    assert "tfidf" in capsys.readouterr().err


@pytest.mark.parametrize("source", ["data/processed/issues.parquet", "models/tfidf_component.joblib",
                                    "prompts/component_v2.md", "reports/llm_test_lock.json"])
def test_reports_reject_frozen_source_mismatch(artifacts, capsys, source):
    from compare import main as compare
    from error_analysis import main as analyze

    reports, _, _ = artifacts
    path = reports.parent / source
    if path.suffix == ".json":
        lock = json.loads(path.read_text(encoding="utf-8"))
        write_json(path, {**lock, "prompt_hash": "different"})
    else:
        path.write_bytes(b"changed contents")
    assert compare(reports) == analyze(reports) == 1
    assert path.name in capsys.readouterr().err


def test_sensitivity_restricts_all_current_feature_labels_to_known_humans(artifacts):
    from compare import main

    reports, _, _ = artifacts
    raw = reports.parent / "data/raw"
    (raw / "events").mkdir(parents=True)
    feature, other = "feature:st.image", "feature:st.button"
    issues = [{"number": 1, "labels": [feature]}, {"number": 2, "labels": [feature, other]}]
    issue_file = raw / "issues.jsonl"
    issue_file.write_text("\n".join(map(json.dumps, issues)), encoding="utf-8")
    def event(label, actor, day):
        return {"label": label, "event": "labeled", "actor": actor,
                "created_at": f"2026-11-{day:02d}T00:00:00Z"}

    write_json(raw / "events/1.json", [event(feature, "maintainer", 2), event(feature, "app[bot]", 1)])
    path = raw / "events/2.json"
    for actor in (None, "app[bot]"):
        write_json(path, [event(feature, "maintainer", 1), event(other, actor, 2)])
        assert main(reports) == 0
        content = (reports / "comparison.md").read_text(encoding="utf-8")
        assert "1/2" in content
        assert "| TF-IDF + LR | 0.500 | 1.000 |" in content
        assert "| LLM | 0.000 | 0.000 |" in content
        assert sha256(path.read_bytes()).hexdigest() in content
        assert sha256(issue_file.read_bytes()).hexdigest() in content
