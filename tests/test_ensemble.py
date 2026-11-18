import json

import pandas as pd
import pytest

from taxonomy import GROUP_NAMES


def test_abstention_counts_as_wrong_in_full_cohort():
    from ensemble import NEEDS_HUMAN, score_predictions

    a, b = GROUP_NAMES[:2]
    scores = score_predictions(
        pd.Series([a, a, b, b]), pd.Series([a, NEEDS_HUMAN, b, NEEDS_HUMAN]),
    )

    scale = 2 / len(GROUP_NAMES)
    assert scores == {
        "n": 4, "coverage": 0.5, "macro_f1_auto": scale, "accuracy_auto": 1.0,
        "macro_f1_all": pytest.approx(scale * 2 / 3),
    }


def test_report_uses_dev_thresholds_on_test_and_joins_by_issue(tmp_path, capsys):
    from ensemble import main

    a, b = GROUP_NAMES[:2]
    dev_llm = tmp_path / "prompt-dev.csv"
    pd.DataFrame({
        "number": [4, 2, 1, 3], "component": [b, a, a, b], "llm_component": [b, b, a, b],
    }).to_csv(dev_llm, index=False)
    pd.DataFrame({
        "number": [1, 2, 3, 4, 5], "component": [a, a, b, b, a], "pred": [a, a, b, a, a],
        f"proba_{a}": [0.95, 0.85, 0.1, 0.50, 0.9],
        f"proba_{b}": [0.05, 0.15, 0.90, 0.50, 0.1],
    }).to_csv(tmp_path / "component_baseline_dev_oof.csv", index=False)

    args = ["--llm-dev", str(dev_llm)]
    assert main(args, reports_dir=tmp_path) == 0
    path = tmp_path / "results_ensemble.json"
    report = json.loads(path.read_text())
    assert "test" not in report
    dev = report["dev"]
    assert dev["tfidf_threshold"]["threshold"] == 0.55
    assert dev["tfidf_threshold_or_human"]["threshold"] == 0.55
    assert dev["tfidf_threshold_or_human"]["coverage"] == 0.75
    assert dev["agree_or_human"]["coverage"] == 0.5
    assert dev["tfidf_only"]["n"] == 4

    pd.DataFrame({
        "number": [11, 10], "component": [b, a], "llm_component": [b, b],
    }).to_csv(tmp_path / "llm_test_predictions.csv", index=False)
    pd.DataFrame({
        "number": [10, 11], "component": [a, b], "pred": [a, b],
        f"proba_{a}": [0.50, 0.1], f"proba_{b}": [0.50, 0.90],
    }).to_csv(tmp_path / "component_baseline_test_predictions.csv", index=False)
    assert main(args, reports_dir=tmp_path) == 0
    report = json.loads(path.read_text())
    assert report["dev"] == dev
    assert report["test"]["tfidf_threshold"]["threshold"] == 0.55
    assert report["test"]["tfidf_threshold"]["accuracy_auto"] == 0.5
    assert report["test"]["tfidf_threshold_or_human"]["coverage"] == 0.5
    assert "| agree_or_human |" in capsys.readouterr().out


def test_threshold_selection_enforces_minimum_dev_coverage():
    from ensemble import select_threshold

    a, b = GROUP_NAMES[:2]
    dev = pd.DataFrame({
        "component": [a, b, b], "pred": [a, b, a], "llm_component": [b, b, b],
        "tfidf_probability": [0.90, 0.85, 0.50],
    })
    policy = "tfidf_threshold_or_human"
    assert select_threshold(dev, policy, 0.6) == 0.55
    assert select_threshold(dev, policy, 0.7) == 0.30
    assert select_threshold(dev.assign(tfidf_probability=0.29), policy, 0.7) is None
