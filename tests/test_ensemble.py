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


def test_report_uses_frozen_thresholds_on_test_and_joins_by_issue(tmp_path, capsys, monkeypatch):
    import ensemble

    main = ensemble.main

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
    (tmp_path / "frozen_test_config.json").write_text(json.dumps({"ensemble": {
        "primary_policy": "tfidf_threshold", "threshold": 0.50,
        "secondary_policies": {"tfidf_threshold_or_human": 0.85, "agree_or_human": None},
    }}))

    def unexpected_selection(*args, **kwargs):
        pytest.fail("Test mode must not select a threshold")

    monkeypatch.setattr(ensemble, "select_threshold", unexpected_selection)
    assert main(args, reports_dir=tmp_path) == 0
    report = json.loads(path.read_text())
    assert report["dev"] == dev
    assert report["test_primary_policy"] == "tfidf_threshold"
    assert report["test"]["tfidf_threshold"]["threshold"] == 0.50
    assert report["test"]["tfidf_threshold"]["accuracy_auto"] == 1.0
    assert report["test"]["tfidf_threshold_or_human"]["threshold"] == 0.85
    assert report["test"]["tfidf_threshold_or_human"]["coverage"] == 0.5
    assert "| agree_or_human |" in capsys.readouterr().out


def test_llm_policies_honor_needs_human_and_report_raw_scores(tmp_path):
    from ensemble import evaluate_policies, load_predictions

    a, b = GROUP_NAMES[:2]
    llm_path, tfidf_path = tmp_path / "llm.csv", tmp_path / "tfidf.csv"
    pd.DataFrame({"number": [1, 2], "component": [a, b], "llm_component": [a, b],
                  "needs_human": [True, False]}).to_csv(llm_path, index=False)
    pd.DataFrame({"number": [1, 2], "component": [a, b], "pred": [a, b],
                  f"proba_{a}": [0.4, 0.2], f"proba_{b}": [0.6, 0.8]}).to_csv(tfidf_path, index=False)
    rows = load_predictions(llm_path, tfidf_path, require_same_issues=True)
    results = evaluate_policies(rows, {"tfidf_threshold": 0.5, "tfidf_threshold_or_human": 0.5})

    for policy in ("llm_only", "agree_or_human", "tfidf_threshold"):
        assert results[policy]["coverage"] == 0.5
        assert results[policy]["raw"]["coverage"] == 1.0
    assert results["tfidf_only"]["coverage"] == 1.0
    assert evaluate_policies(rows, {"tfidf_threshold": 0.3})["tfidf_threshold"]["coverage"] == 1.0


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
