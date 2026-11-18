import csv
import json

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
    common = [{"number": i, "component": label, "title": f"Title {i} | Literal",
               "url": f"https://github.com/streamlit/streamlit/issues/{i}"}
              for i, label in [(1, a), (2, b)]]
    llm = {
        "complete": True, "n_test": 2, "model": "openai/gpt-oss-20b",
        "test_macro_f1": 0.2, "test_accuracy": 0.0, "needs_human_rate": 0.5,
        "confident_macro_f1": 0.1, "coverage": 0.5, "latency_p50_ms": 50,
        "latency_p95_ms": 70, "prompt_tokens": 1_000_000, "completion_tokens": 1_000_000,
        "cost_usd": 0, "labels": [a, b], "confusion_columns": [a, b, "no_prediction"],
        "confusion_matrix": [[0, 1, 0], [1, 0, 0]],
        "misfiled": {"n_test": 2, "n_positive": 1, "precision": 0.5, "recall": 1, "f1": 0.66},
    }
    baseline = {
        "n_test": 2, "labels": [a, b],
        "results": {
            "majority": {"test_macro_f1": 0.03, "test_accuracy": 0.5, "latency_ms_per_issue": 1.1},
            "tfidf": {"test_macro_f1": 0.05, "test_accuracy": 0.5, "latency_ms_per_issue": 2.1,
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
    from compare import main

    reports, llm, _ = artifacts
    assert main(reports) == 0
    content = (reports / "comparison.md").read_text(encoding="utf-8")
    assert "$0.375000" in content
    assert "50.0%" in content
    assert "4 | 2" in content
    assert "2 | 1" in content
    assert "Tập đánh giá misfiled khác nhau" in content
    llm["model"] = "unknown-model"
    write_json(reports / "results_llm_test.json", llm)
    assert main(reports) == 0
    assert "chưa có giá" in (reports / "comparison.md").read_text(encoding="utf-8")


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
