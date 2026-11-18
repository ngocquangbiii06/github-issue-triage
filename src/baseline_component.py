"""Train and evaluate the majority and TF-IDF component baselines offline."""
from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.metrics import (
    accuracy_score, confusion_matrix, f1_score, make_scorer, precision_recall_fscore_support,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict, cross_val_score

from baseline import make_pipe
from taxonomy import GROUP_NAMES

DATASET = Path("data/processed/issues.parquet")
REPORTS = Path("reports")
MODEL_PATH = Path("models/tfidf_component.joblib")


def class_counts(labels: pd.Series) -> dict[str, int]:
    counts = labels.value_counts()
    return {name: int(counts.get(name, 0)) for name in GROUP_NAMES}


def evaluate(truth: pd.Series, predictions: np.ndarray) -> dict:
    precision, recall, f1, support = precision_recall_fscore_support(
        truth, predictions, labels=GROUP_NAMES, zero_division=0,
    )
    return {
        "test_macro_f1": float(f1.mean()),
        "test_accuracy": float(accuracy_score(truth, predictions)),
        "per_class": {
            label: {"precision": float(p), "recall": float(r), "f1": float(f), "support": int(n)}
            for label, p, r, f, n in zip(GROUP_NAMES, precision, recall, f1, support)
        },
        "confusion_matrix": confusion_matrix(truth, predictions, labels=GROUP_NAMES).tolist(),
    }


def top_terms(model) -> dict[str, list[str]]:
    terms = model.named_steps["tfidf"].get_feature_names_out()
    classifier = model.named_steps["clf"]
    weights = classifier.coef_
    if len(classifier.classes_) == 2:
        weights = np.vstack((-weights[0], weights[0]))
    return {label: terms[np.argsort(-row, kind="stable")[:10]].tolist()
            for label, row in zip(classifier.classes_, weights)}


def _add_probabilities(rows: pd.DataFrame, probabilities: np.ndarray,
                       classes: np.ndarray) -> pd.DataFrame:
    columns = pd.DataFrame(
        probabilities, index=rows.index, columns=[f"proba_{label}" for label in classes],
    )
    return pd.concat([rows, columns], axis=1)


def out_of_fold_predictions(model, dev: pd.DataFrame, cv: StratifiedKFold) -> pd.DataFrame:
    probabilities = cross_val_predict(
        model, dev.text_component, dev.component, cv=cv, method="predict_proba",
    )
    # cross_val_predict encodes labels in sorted order before fitting each clone.
    classes = np.unique(dev.component)
    rows = dev[["number", "component"]].assign(pred=classes[probabilities.argmax(axis=1)])
    return _add_probabilities(rows, probabilities, classes)


def _write_results(path: Path, results: dict) -> None:
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
        # Preserve recorded timings when a rerun only refreshes prediction artifacts.
        for name, metrics in results["results"].items():
            prior_metrics = previous["results"][name]
            if "latency_ms_per_issue" in prior_metrics:
                prior_metrics["latency_ms_per_issue"] = metrics["latency_ms_per_issue"]
        if previous == results:
            return
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        pass
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


def main():
    dataset = pd.read_parquet(DATASET)
    dataset = dataset[dataset.component.isin(GROUP_NAMES)]
    dev = dataset[dataset.split == "dev"]
    test = dataset[dataset.split == "test"]
    if test.empty:
        raise ValueError("The test split has no single-component issues")

    cv = StratifiedKFold(5, shuffle=True, random_state=42)
    macro_f1 = make_scorer(f1_score, labels=GROUP_NAMES, average="macro", zero_division=0)
    majority = DummyClassifier(strategy="most_frequent")
    majority_cv = cross_val_score(majority, dev.text_component, dev.component, cv=cv, scoring=macro_f1)
    majority.fit(dev.text_component, dev.component)

    grid = GridSearchCV(
        make_pipe().set_params(tfidf__max_df=1.0),
        {"clf__C": [0.3, 1, 3, 10]},
        scoring=macro_f1,
        cv=cv,
        error_score="raise",
    )
    grid.fit(dev.text_component, dev.component)
    model = grid.best_estimator_

    started = time.perf_counter()
    majority_predictions = majority.predict(test.text_component)
    majority_latency = (time.perf_counter() - started) * 1000 / len(test)

    started = time.perf_counter()
    probabilities = model.predict_proba(test.text_component)
    winners = probabilities.argmax(axis=1)
    predictions = model.classes_[winners]
    latency = (time.perf_counter() - started) * 1000 / len(test)

    results = {
        "labels": GROUP_NAMES,
        "n_dev": len(dev),
        "n_test": len(test),
        "class_counts": {"dev": class_counts(dev.component), "test": class_counts(test.component)},
        "results": {
            "majority": {
                "dev_cv_macro_f1": float(majority_cv.mean()),
                "latency_ms_per_issue": majority_latency,
                **evaluate(test.component, majority_predictions),
            },
            "tfidf": {
                "params": grid.best_params_,
                "dev_cv_macro_f1": float(grid.best_score_),
                "latency_ms_per_issue": latency,
                "top_terms": top_terms(model),
                **evaluate(test.component, predictions),
            },
        },
    }
    output_predictions = test[["number", "url", "title", "component"]].assign(
        pred=predictions, pred_probability=probabilities[np.arange(len(test)), winners]
    )
    output_predictions = _add_probabilities(output_predictions, probabilities, model.classes_)
    dev_predictions = out_of_fold_predictions(model, dev, cv)
    REPORTS.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    output_predictions.to_csv(REPORTS / "component_baseline_test_predictions.csv", index=False, encoding="utf-8")
    dev_predictions.to_csv(REPORTS / "component_baseline_dev_oof.csv", index=False, encoding="utf-8")
    _write_results(REPORTS / "results_component_baseline.json", results)
    print(f"Component baseline: dev={len(dev)}, test={len(test)}, reports={REPORTS}")


if __name__ == "__main__":
    main()
