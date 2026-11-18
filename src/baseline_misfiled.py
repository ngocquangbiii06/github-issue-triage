"""Evaluate detection of issues submitted with the wrong form, offline."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve, precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from baseline import LABELS, make_pipe

DATASET = Path("data/processed/issues.parquet")
OUT = Path("reports/results_misfiled_baseline.json")


def opposite_probabilities(probabilities: np.ndarray, template_labels: pd.Series, classes) -> np.ndarray:
    template_columns = pd.Index(classes).get_indexer(template_labels)
    return probabilities[np.arange(len(template_labels)), 1 - template_columns]


def choose_threshold(scores: np.ndarray, truth: np.ndarray) -> float | None:
    """Maximize dev F1, favoring the higher threshold on ties."""
    if not truth.any():
        return None
    precision, recall, thresholds = precision_recall_curve(truth, scores)
    # The last precision/recall pair corresponds to predicting no positives.
    precision, recall = precision[:-1], recall[:-1]
    numerator = 2 * precision * recall
    f1 = np.divide(numerator, precision + recall, out=np.zeros_like(numerator), where=precision + recall != 0)
    return float(thresholds[np.flatnonzero(f1 == f1.max())[-1]])


def metrics(truth: np.ndarray, predictions: np.ndarray) -> dict:
    precision, recall, f1, _ = precision_recall_fscore_support(
        truth, predictions, average="binary", zero_division=0,
    )
    return {"precision": float(precision), "recall": float(recall), "f1": float(f1)}


def evaluate(dataset: pd.DataFrame) -> dict:
    eligible = dataset.misfiled.notna() & dataset.template_label.isin(LABELS)
    dev = dataset[(dataset.split == "dev") & dataset.target.isin(LABELS)]
    test = dataset[(dataset.split == "test") & eligible]
    dev_has_template = eligible.loc[dev.index].to_numpy()

    model = make_pipe()
    cv = StratifiedKFold(5, shuffle=True, random_state=42)
    out_of_fold = cross_val_predict(model, dev.text_clean, dev.target, cv=cv, method="predict_proba")
    dev_labeled = dev.loc[dev_has_template]
    # cross_val_predict returns probabilities in sorted class order.
    dev_scores = opposite_probabilities(out_of_fold[dev_has_template], dev_labeled.template_label, sorted(LABELS))
    dev_truth = dev_labeled.misfiled.to_numpy(dtype=bool)
    threshold = choose_threshold(dev_scores, dev_truth)
    model.fit(dev.text_clean, dev.target)

    truth = test.misfiled.to_numpy(dtype=bool)
    never = np.zeros(len(test), dtype=bool)
    flagged = never
    if len(test) and threshold is not None:
        scores = opposite_probabilities(model.predict_proba(test.text_clean), test.template_label, model.classes_)
        flagged = scores >= threshold
    return {
        "threshold": threshold,
        "n_dev": len(dev),
        "n_dev_labeled": len(dev_labeled),
        "n_dev_positive": int(dev_truth.sum()),
        "n_test": len(test),
        "n_test_positive": int(truth.sum()),
        "results": {"tfidf": metrics(truth, flagged), "never_misfiled": metrics(truth, never)},
    }


def main():
    results = evaluate(pd.read_parquet(DATASET))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"Misfiled baseline: test={results['n_test']}, positives={results['n_test_positive']}, report={OUT}")


if __name__ == "__main__":
    main()
