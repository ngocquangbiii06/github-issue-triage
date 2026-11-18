"""Evaluate a Groq prompt on dev or run the single locked component test."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support

import config
from baseline_misfiled import metrics as binary_metrics
from llm_classifier import LLMClassifier, QuotaExhausted

DATASET = config.ROOT / "data" / "processed" / "issues.parquet"
REPORTS = config.ROOT / "reports"
DEV_SEED = 42
NO_PREDICTION = "no_prediction"
PREDICTION_FIELDS = (
    "number", "url", "title", "component", "llm_component", "confidence", "needs_human",
    "form_type_guess", "template_label", "target", "misfiled", "llm_misfiled", "reason",
)
DEV_PREDICTION_FIELDS = (
    "number", "component", "llm_component", "confidence", "needs_human", "form_type_guess",
    "template_label", "target", "misfiled", "llm_misfiled", "status",
)


class LockRefused(ValueError):
    """The held-out test is active, completed, or locked to another configuration."""


def select_issues(dataset: pd.DataFrame, split: str, limit: int | None = None,
                  seed: int = DEV_SEED) -> list[dict]:
    eligible = dataset[dataset.split.eq(split) & dataset.component.isin(config.GROUP_NAMES)]
    eligible = eligible.sort_values("number")
    items = eligible.astype(object).where(eligible.notna(), None).to_dict("records")
    if split != "dev" or limit is None or limit >= len(items):
        return items

    strata = {name: [] for name in config.GROUP_NAMES}
    for item in items:
        strata[item["component"]].append(item)
    strata = {name: group for name, group in strata.items() if group}
    minimum = int(limit >= len(strata))
    sizes = dict.fromkeys(strata, minimum)
    targets = {name: limit * len(group) / len(items) for name, group in strata.items()}
    for _ in range(limit - minimum * len(strata)):
        available = (name for name, group in strata.items() if sizes[name] < len(group))
        name = max(available, key=lambda name: targets[name] - sizes[name])
        sizes[name] += 1
    rng = random.Random(seed)
    sampled = [item for name, group in strata.items() for item in rng.sample(group, sizes[name])]
    rng.shuffle(sampled)
    return sampled


def summarize(rows: list[dict], calls: list[dict]) -> dict:
    labels = list(config.GROUP_NAMES)
    truth = [row["component"] for row in rows]
    predicted = [row["llm_component"] or NO_PREDICTION for row in rows]
    columns = [*labels, NO_PREDICTION]
    if rows:
        precision, recall, f1, support = precision_recall_fscore_support(
            truth, predicted, labels=labels, zero_division=0,
        )
        matrix = confusion_matrix(truth, predicted, labels=columns)[:len(labels)]
    else:
        precision, recall, f1, support = np.zeros((4, len(labels)))
        matrix = np.zeros((len(labels), len(columns)), dtype=int)
    confident = [row for row in rows if not row["needs_human"]]
    confident_f1 = None
    if confident:
        _, _, scores, _ = precision_recall_fscore_support(
            [row["component"] for row in confident], [row["llm_component"] for row in confident],
            labels=labels, zero_division=0,
        )
        confident_f1 = float(scores.mean())

    known_forms = [row for row in rows if row["misfiled"] is not None]
    form_truth = np.array([row["misfiled"] for row in known_forms], dtype=bool)
    form_flags = np.array([row["llm_misfiled"] is True for row in known_forms], dtype=bool)
    misfiled = {
        "n_test": len(known_forms), "n_positive": int(form_truth.sum()),
        "n_no_prediction": sum(row["llm_misfiled"] is None for row in known_forms),
        **(binary_metrics(form_truth, form_flags) if known_forms
           else dict.fromkeys(("precision", "recall", "f1"))),
    }

    latencies = [call["latency_ms"] for call in calls]
    p50, p95 = np.percentile(latencies, [50, 95]).tolist() if latencies else (None, None)
    return {
        "labels": labels, "confusion_columns": columns, "confusion_matrix": matrix.tolist(),
        "test_macro_f1": float(f1.mean()) if rows else None,
        "test_accuracy": float(accuracy_score(truth, predicted)) if rows else None,
        "per_class": {
            label: {"precision": float(p), "recall": float(r), "f1": float(f), "support": int(n)}
            for label, p, r, f, n in zip(labels, precision, recall, f1, support)
        },
        "needs_human_rate": (len(rows) - len(confident)) / len(rows) if rows else None,
        "confident_macro_f1": confident_f1,
        "coverage": len(confident) / len(rows) if rows else None,
        "misfiled": misfiled,
        "latency_p50_ms": p50, "latency_p95_ms": p95, "n_api_calls": len(calls),
        "prompt_tokens": sum(call["prompt_tokens"] or 0 for call in calls),
        "completion_tokens": sum(call["completion_tokens"] or 0 for call in calls),
        "n_errors": predicted.count(NO_PREDICTION),
        "cost_usd": 0,
    }


@contextmanager
def _atomic_text(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False,
    ) as handle:
        temporary = Path(handle.name)
        try:
            yield handle
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temporary.replace(path)
        finally:
            handle.close()
            temporary.unlink(missing_ok=True)


def _write_json(path: Path, report: dict) -> None:
    with _atomic_text(path) as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def _test_run_guard(reports_dir: Path):
    # Lock a stable cache file while replacing report and lock JSONs atomically.
    key = os.path.normcase(str(reports_dir.resolve()))
    guard = config.CACHE_DIR / "eval-locks" / hashlib.sha256(key.encode()).hexdigest()
    guard.parent.mkdir(parents=True, exist_ok=True)
    with guard.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise LockRefused("A test evaluation is already running.") from exc
        yield


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=config.ROOT, capture_output=True, text=True, check=True,
        )
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _start_test(path: Path, identity: dict) -> dict:
    if path.exists():
        lock = _read_json(path)
        if any(lock.get(key) != identity[key] for key in ("prompt_hash", "model")):
            raise LockRefused("The test is locked to a different prompt or model.")
        if lock.get("complete") is not False:
            raise LockRefused("The locked test cannot be run again after completion.")
        return lock
    lock = {
        **identity, "started_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_commit(), "complete": False,
    }
    _write_json(path, lock)
    return lock


def _prediction_row(issue: dict, result: dict) -> dict:
    return {
        "number": issue["number"], "url": issue.get("url"), "title": issue.get("title"),
        "component": issue["component"], "llm_component": result["component"],
        "confidence": result["confidence"], "needs_human": result["needs_human"],
        "form_type_guess": result["form_type_guess"], "template_label": issue.get("template_label"),
        "target": issue.get("target"), "misfiled": issue.get("misfiled"),
        "llm_misfiled": result["is_misfiled"], "reason": result["reason"],
    }


def _run(classifier: LLMClassifier, issues: list[dict], split: str,
         limit: int | None, reports_dir: Path, seed: int = DEV_SEED) -> int:
    is_test = split == "test"
    identity = {
        "prompt_hash": classifier.prompt_hash, "prompt_version": classifier.prompt_version,
        "model": classifier.model,
    }
    lock_path = reports_dir / "llm_test_lock.json"
    csv_path = reports_dir / "llm_test_predictions.csv"
    lock = _start_test(lock_path, identity) if is_test else None
    if is_test:
        path = reports_dir / "results_llm_test.json"
    else:
        model_slug = re.sub(r"[^a-zA-Z0-9_.-]+", "_", classifier.model)
        seed_suffix = f"__seed{seed}" if seed != DEV_SEED else ""
        name = f"{classifier.prompt_version}__{model_slug}__n{limit}{seed_suffix}"
        path = reports_dir / "llm_dev_runs" / f"{name}.json"
        csv_path = path.with_suffix(".csv")

    # Tie a checkpoint to the exact issue inputs and labels selected for the run.
    sample_hash = hashlib.sha256(json.dumps(issues, sort_keys=True, default=str).encode()).hexdigest()
    metadata = {
        **identity, "split": split, "limit": limit, "sample_hash": sample_hash,
        "n_selected": len(issues),
    }
    if is_test:
        metadata["n_test"] = len(issues)
    elif seed != DEV_SEED:
        metadata["seed"] = seed
    previous = _read_json(path) if path.exists() else {}
    matches = all(previous.get(key) == value for key, value in metadata.items() if key != "prompt_version")
    if is_test and previous and not matches:
        raise LockRefused("The locked test checkpoint does not match the selected issues or configuration.")
    if is_test and matches and previous["complete"] and csv_path.is_file():
        # Recover if the reports were written just before the previous process stopped.
        _write_json(lock_path, {**lock, "complete": True})
        return 0

    rows, calls, headers = [], [], None
    if matches and not previous["complete"]:
        rows = previous["predictions"]
        calls = previous["api_calls"]
        headers = previous["rate_limit_headers"]

    def save_csv() -> None:
        fields = PREDICTION_FIELDS if is_test else DEV_PREDICTION_FIELDS
        with _atomic_text(csv_path) as handle:
            writer = csv.DictWriter(
                handle, fieldnames=fields, extrasaction="raise" if is_test else "ignore",
            )
            writer.writeheader()
            if is_test:
                writer.writerows(rows)
            else:
                writer.writerows(
                    {**row, "status": "ok" if row["llm_component"] is not None else "error"}
                    for row in rows
                )

    def save(complete: bool, *, stopped: bool = False) -> None:
        summary = summarize(rows, calls)
        if not is_test:
            summary["macro_f1"] = summary.pop("test_macro_f1")
            summary["accuracy"] = summary.pop("test_accuracy")
            summary["misfiled"]["n_evaluated"] = summary["misfiled"].pop("n_test")
        result = {
            **metadata, **summary, "complete": complete, "n_completed": len(rows),
            "rate_limit_headers": headers,
        }
        if not complete:
            result.update(predictions=rows, api_calls=calls)
        _write_json(path, result)
        if stopped and not is_test:
            save_csv()

    try:
        for issue in issues[len(rows):]:
            result = classifier.classify(issue)
            calls.extend(result["calls"])
            if result["rate_limit_headers"] is not None:
                headers = result["rate_limit_headers"]
            if result.get("error") in {"http_401", "http_403", "http_404"}:
                save(complete=False, stopped=True)
                print(f"Groq rejected the credentials or model ({result['error']}). "
                      f"Saved {len(rows)}/{len(issues)} predictions to {path}.", file=sys.stderr)
                return 1
            rows.append(_prediction_row(issue, result))
            # Keep both predictions and usage resumable if the process exits early.
            save(complete=False)
    except QuotaExhausted as exc:
        calls.extend(exc.calls)
        if exc.rate_limit_headers is not None:
            headers = exc.rate_limit_headers
        save(complete=False, stopped=True)
        print(f"{exc} Saved {len(rows)}/{len(issues)} predictions to {path}.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        save(complete=False, stopped=True)
        return 130

    save_csv()
    save(complete=True)
    if is_test:
        _write_json(lock_path, {**lock, "complete": True})
    print(f"Completed {len(rows)} {split} predictions. Report written to {path}.")
    return 0


def main(argv: list[str] | None = None, *, dataset_path: Path = DATASET,
         reports_dir: Path = REPORTS) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test"), required=True)
    parser.add_argument("--limit", type=int, help="Number of dev issues to sample.")
    parser.add_argument("--seed", type=int, help=f"Dev sampling seed (default: {DEV_SEED}).")
    parser.add_argument("--prompt", type=Path)
    parser.add_argument("--model")
    args = parser.parse_args(argv)
    if args.split == "dev" and (args.limit is None or args.limit <= 0):
        parser.error("--split dev requires a positive --limit.")
    if args.split == "test" and args.limit is not None:
        parser.error("--limit is only allowed on dev.")
    if args.split == "test" and args.seed is not None:
        parser.error("--seed is only allowed on dev.")

    try:
        seed = DEV_SEED if args.seed is None else args.seed
        issues = select_issues(pd.read_parquet(dataset_path), args.split, args.limit, seed)
        if not issues:
            raise ValueError(f"No single-component issues found in {args.split}.")
        classifier = LLMClassifier(model=args.model, prompt_path=args.prompt)
        with _test_run_guard(reports_dir) if args.split == "test" else nullcontext():
            return _run(classifier, issues, args.split, args.limit, reports_dir, seed)
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
