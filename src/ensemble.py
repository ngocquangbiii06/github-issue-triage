"""Evaluate component ensemble policies using saved TF-IDF and LLM predictions."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from compare import REPORTS, _read_predictions, markdown_table
from taxonomy import GROUP_NAMES

NEEDS_HUMAN = "needs_human"
THRESHOLDS = tuple(percent / 100 for percent in range(30, 96, 5))
THRESHOLD_POLICIES = ("tfidf_threshold", "tfidf_threshold_or_human")
LLM_POLICIES = ("llm_only", "agree_or_human", "tfidf_threshold")
POLICIES = ("tfidf_only", "llm_only", "agree_or_human", *THRESHOLD_POLICIES)
METRICS = ("coverage", "macro_f1_auto", "accuracy_auto", "macro_f1_all")


def _parse_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().casefold()
    if text in {"", "false", "0", "no", "none", "nan"}:
        return False
    if text in {"true", "1", "yes"}:
        return True
    raise ValueError(f"Invalid boolean value for needs_human: {value!r}")


def _valid_threshold(value, policy: str, filename: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError(f"Invalid threshold for {policy} in {filename}: {value!r}")
    return float(value)


def _load_frozen_ensemble(reports_dir: Path) -> tuple[str, dict[str, float | None]]:
    path = reports_dir / "frozen_test_config.json"
    if not path.is_file():
        raise ValueError(f"Missing {path.name} for test ensemble evaluation.")
    data = json.loads(path.read_text(encoding="utf-8"))
    ensemble_cfg = data.get("ensemble")
    if not isinstance(ensemble_cfg, dict):
        raise ValueError(f"Missing 'ensemble' configuration in {path.name}.")
    primary_policy = ensemble_cfg.get("primary_policy")
    if primary_policy not in POLICIES:
        raise ValueError(f"Invalid primary_policy in {path.name}: {primary_policy!r}")
    thresholds: dict[str, float | None] = dict.fromkeys(THRESHOLD_POLICIES)
    secondary = ensemble_cfg.get("secondary_policies") or {}
    if not isinstance(secondary, dict):
        raise ValueError(f"Invalid secondary_policies in {path.name}.")
    for policy, threshold in secondary.items():
        if policy not in POLICIES:
            raise ValueError(f"Invalid secondary policy in {path.name}: {policy!r}")
        if policy in THRESHOLD_POLICIES:
            thresholds[policy] = _valid_threshold(threshold, policy, path.name)
    if primary_policy in THRESHOLD_POLICIES:
        threshold = _valid_threshold(ensemble_cfg.get("threshold"), primary_policy, path.name)
        if threshold is None:
            raise ValueError(f"Primary policy {primary_policy} requires a numeric threshold in {path.name}.")
        thresholds[primary_policy] = threshold
    return primary_policy, thresholds


def load_predictions(llm_path: Path, tfidf_path: Path, *, require_same_issues: bool) -> pd.DataFrame:
    llm_rows = _read_predictions(llm_path)
    tfidf_rows = _read_predictions(tfidf_path)
    if (not llm_rows or not llm_rows.keys() <= tfidf_rows.keys()
            or (require_same_issues and llm_rows.keys() != tfidf_rows.keys())):
        raise ValueError(f"Missing or mismatched issue numbers in {llm_path.name} and {tfidf_path.name}.")

    rows = []
    for number, llm in llm_rows.items():
        tfidf = tfidf_rows[number]
        component, pred = tfidf["component"], tfidf["pred"]
        if component != llm["component"] or component not in GROUP_NAMES:
            raise ValueError(f"Invalid or mismatched ground truth for issue {number}.")
        probability = float(tfidf[f"proba_{pred}"])
        if pred not in GROUP_NAMES or not 0 <= probability <= 1:
            raise ValueError(f"Invalid TF-IDF prediction for issue {number}.")
        llm_pred = llm["llm_component"]
        raw_llm = llm_pred if llm_pred in GROUP_NAMES else NEEDS_HUMAN
        needs_human = _parse_bool(llm.get("needs_human", False))
        rows.append({
            "component": component,
            "pred": pred,
            "tfidf_probability": probability,
            "llm_component": NEEDS_HUMAN if needs_human else raw_llm,
            "llm_component_raw": raw_llm,
        })
    return pd.DataFrame(rows)


def apply_policy(rows: pd.DataFrame, policy: str, threshold: float | None = None) -> pd.Series:
    if policy == "tfidf_only":
        return rows.pred
    if policy == "llm_only":
        return rows.llm_component
    if policy == "agree_or_human":
        return rows.pred.where(rows.pred.eq(rows.llm_component), NEEDS_HUMAN)
    if policy in THRESHOLD_POLICIES and threshold is not None:
        fallback = rows.llm_component if policy == "tfidf_threshold" else NEEDS_HUMAN
        return rows.pred.where(rows.tfidf_probability.ge(threshold), fallback)
    raise ValueError(f"Unsupported policy or missing threshold: {policy}")


def score_predictions(truth: pd.Series, predictions: pd.Series) -> dict:
    automated = predictions.ne(NEEDS_HUMAN)
    auto_truth, auto_predictions = truth[automated], predictions[automated]
    has_auto = bool(automated.any())
    f1_options = {"labels": GROUP_NAMES, "average": "macro", "zero_division": 0}
    return {
        "n": len(truth),
        "coverage": float(automated.mean()),
        "macro_f1_auto": f1_score(auto_truth, auto_predictions, **f1_options) if has_auto else None,
        "accuracy_auto": accuracy_score(auto_truth, auto_predictions) if has_auto else None,
        # The sentinel contributes false negatives for the true labels without adding a new class.
        "macro_f1_all": f1_score(truth, predictions, **f1_options),
    }


def select_threshold(dev: pd.DataFrame, policy: str, min_coverage: float) -> float | None:
    candidates = []
    for threshold in THRESHOLDS:
        scores = score_predictions(dev.component, apply_policy(dev, policy, threshold))
        if scores["coverage"] >= min_coverage and scores["macro_f1_auto"] is not None:
            candidates.append((scores["macro_f1_auto"], scores["coverage"], -threshold))
    # Break ties by serving more issues, then by choosing the lower threshold.
    return -max(candidates)[2] if candidates else None


def evaluate_policies(rows: pd.DataFrame, thresholds: dict) -> dict:
    unknown = set(thresholds) - set(POLICIES)
    if unknown:
        raise ValueError(f"Unsupported policy: {', '.join(sorted(unknown))}")
    results = {}
    has_raw = "llm_component_raw" in rows.columns
    raw_rows = rows.assign(llm_component=rows["llm_component_raw"]) if has_raw else rows
    for policy in POLICIES:
        if policy in THRESHOLD_POLICIES and policy not in thresholds:
            continue
        threshold = thresholds.get(policy)
        if policy in thresholds and threshold is None:
            entry = {"n": len(rows), **dict.fromkeys(METRICS)}
            if policy in LLM_POLICIES:
                entry["raw"] = {"n": len(rows), **dict.fromkeys(METRICS)}
        else:
            entry = score_predictions(rows.component, apply_policy(rows, policy, threshold))
            if policy in LLM_POLICIES:
                entry["raw"] = score_predictions(
                    raw_rows.component, apply_policy(raw_rows, policy, threshold),
                )
        if policy in thresholds:
            entry["threshold"] = threshold
        results[policy] = entry
    return results


def render_table(results: dict) -> str:
    rows = []
    for policy, scores in results.items():
        raw = scores.get("raw") or {}
        values = (
            scores.get("threshold"),
            *(scores[key] for key in METRICS),
            raw.get("coverage"),
            raw.get("macro_f1_auto"),
        )
        rows.append((policy, scores["n"], *(f"{value:.3f}" if value is not None else "-" for value in values)))
    return markdown_table(
        ("Policy", "n", "Threshold", "Coverage", "Auto macro-F1", "Auto accuracy", "Full macro-F1",
         "Raw coverage", "Raw auto macro-F1"),
        rows,
    )


def main(argv: list[str] | None = None, *, reports_dir: Path = REPORTS) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llm-dev", type=Path, required=True)
    parser.add_argument("--min-coverage", type=float, default=0.7)
    args = parser.parse_args(argv)
    if not 0 <= args.min_coverage <= 1:
        parser.error("--min-coverage must be between 0 and 1.")

    try:
        llm_test = reports_dir / "llm_test_predictions.csv"
        out_path = reports_dir / "results_ensemble.json"
        if llm_test.is_file():
            primary_policy, frozen_thresholds = _load_frozen_ensemble(reports_dir)
            test = load_predictions(
                llm_test, reports_dir / "component_baseline_test_predictions.csv", require_same_issues=True,
            )
            existing_dev = None
            if out_path.is_file():
                existing = json.loads(out_path.read_text(encoding="utf-8"))
                existing_dev = existing.get("dev") if isinstance(existing, dict) else None
            if existing_dev is None:
                dev = load_predictions(
                    args.llm_dev, reports_dir / "component_baseline_dev_oof.csv", require_same_issues=False,
                )
                existing_dev = evaluate_policies(dev, frozen_thresholds)
            report = {
                "llm_dev": str(args.llm_dev),
                "min_coverage": args.min_coverage,
                "dev": existing_dev,
                "test_primary_policy": primary_policy,
                "test": evaluate_policies(test, frozen_thresholds),
            }
        else:
            dev = load_predictions(
                args.llm_dev, reports_dir / "component_baseline_dev_oof.csv", require_same_issues=False,
            )
            thresholds = {policy: select_threshold(dev, policy, args.min_coverage) for policy in THRESHOLD_POLICIES}
            report = {
                "llm_dev": str(args.llm_dev),
                "min_coverage": args.min_coverage,
                "dev": evaluate_policies(dev, thresholds),
            }
        out_path.write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8",
        )
    except (KeyError, TypeError, ValueError, OSError) as exc:
        print(f"Cannot evaluate ensemble: {exc}", file=sys.stderr)
        return 1

    for split in ("dev", "test"):
        if split in report:
            print(f"## {split}\n\n{render_table(report[split])}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
