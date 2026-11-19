import json

import pandas as pd
import pytest

import significance


def _write(tmp_path, truth, llm, tfidf, proba):
    numbers = list(range(1, len(truth) + 1))
    pd.DataFrame({"number": numbers, "component": truth, "llm_component": llm}).to_csv(
        tmp_path / "llm_test_predictions.csv", index=False)
    pd.DataFrame({"number": numbers, "component": truth, "pred": tfidf, "pred_probability": proba}).to_csv(
        tmp_path / "component_baseline_test_predictions.csv", index=False)
    (tmp_path / "frozen_test_config.json").write_text(json.dumps({"ensemble": {"threshold": 0.5}}))


def test_hybrid_routes_low_confidence_to_llm(tmp_path):
    _write(tmp_path, ["a", "b", "a", "b"], ["a", "b", "a", "a"], ["a", "a", "b", "b"], [0.9, 0.4, 0.3, 0.8])
    df = significance.load(tmp_path)
    assert df["routed_to_llm"].tolist() == [False, True, True, False]
    assert df["hybrid"].tolist() == ["a", "b", "a", "b"]


def test_mcnemar_exact_counts_discordant_pairs(tmp_path):
    _write(tmp_path, ["a"] * 6, ["a"] * 5 + ["b"], ["b"] * 4 + ["a"] * 2, [0.9] * 6)
    only_llm, only_tfidf, p = significance.mcnemar_exact(significance.load(tmp_path), "llm", "tfidf")
    assert (only_llm, only_tfidf) == (4, 1)
    assert p == pytest.approx(2 * (1 + 5) / 32)


def test_mismatched_ground_truth_is_rejected(tmp_path):
    _write(tmp_path, ["a", "b"], ["a", "b"], ["a", "b"], [0.9, 0.9])
    tfidf = pd.read_csv(tmp_path / "component_baseline_test_predictions.csv")
    tfidf.loc[0, "component"] = "b"
    tfidf.to_csv(tmp_path / "component_baseline_test_predictions.csv", index=False)
    with pytest.raises(ValueError):
        significance.load(tmp_path)
