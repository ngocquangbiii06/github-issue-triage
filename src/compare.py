"""Generate a Markdown comparison from the completed test artifacts."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

from sklearn.metrics import accuracy_score, f1_score

import config
from build_dataset import actor_is_bot, last_label_actors, read_snapshot

REPORTS = config.ROOT / "reports"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require_file(path: Path) -> str:
    if not path.is_file():
        raise ValueError(f"Missing required source file {path.name}.")
    return _sha256(path)


def _read_predictions(path: Path) -> dict[str, dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = {}
        for row in csv.DictReader(handle):
            number = row["number"]
            if number in rows:
                raise ValueError(f"Duplicate issue {number} in {path.name}.")
            rows[number] = row
        return rows


def _verify_frozen_sources(reports_dir: Path, llm: dict) -> list[tuple[str, str]]:
    root = reports_dir.parent
    frozen_path = reports_dir / "frozen_test_config.json"
    lock_path = reports_dir / "llm_test_lock.json"
    if not frozen_path.is_file():
        raise ValueError(f"Missing {frozen_path.name}.")
    if not lock_path.is_file():
        raise ValueError(f"Missing {lock_path.name}.")
    frozen = _read_json(frozen_path)
    lock = _read_json(lock_path)
    if lock.get("complete") is not True:
        raise ValueError(f"Test lock {lock_path.name} is not complete.")

    llm_cfg = frozen["llm"]
    prompt_rel = llm_cfg.get("prompt_path", "prompts/component_v2.md")
    checks = (
        ("data/processed/issues.parquet", root / "data/processed/issues.parquet", frozen["data"]["issues_parquet_sha256"]),
        ("models/tfidf_component.joblib", root / "models/tfidf_component.joblib", frozen["tfidf"]["model_sha256"]),
        (prompt_rel, root / prompt_rel, llm_cfg["prompt_file_sha256"]),
    )
    verified = []
    for label, path, expected in checks:
        digest = _require_file(path)
        if digest != expected:
            raise ValueError(f"Frozen source sha256 mismatch for {path.name}.")
        verified.append((label, digest))

    if lock.get("prompt_hash") != llm_cfg.get("rendered_prompt_hash") or lock.get("model") != llm_cfg.get("model"):
        raise ValueError(f"Frozen config mismatch in {lock_path.name}.")
    if llm.get("model") != lock.get("model") or ("prompt_hash" in llm and llm.get("prompt_hash") != lock.get("prompt_hash")):
        raise ValueError(f"LLM results mismatch {lock_path.name}.")
    return verified


def _verify_csv_metrics(llm: dict, baseline: dict, pairs: list[tuple[dict, dict]]) -> None:
    truth = [llm_row["component"] for llm_row, _ in pairs]
    llm_pred = [llm_row["llm_component"] or "no_prediction" for llm_row, _ in pairs]
    llm_f1 = float(f1_score(truth, llm_pred, labels=llm["labels"], average="macro", zero_division=0))
    llm_acc = float(accuracy_score(truth, llm_pred))
    if abs(llm_f1 - float(llm["test_macro_f1"])) > 1e-9 or abs(llm_acc - float(llm["test_accuracy"])) > 1e-9:
        raise ValueError("LLM CSV metrics disagree with results_llm_test.json.")

    tfidf_pred = [base_row["pred"] for _, base_row in pairs]
    tfidf_f1 = float(f1_score(truth, tfidf_pred, labels=baseline["labels"], average="macro", zero_division=0))
    tfidf_acc = float(accuracy_score(truth, tfidf_pred))
    tfidf_reported = baseline["results"]["tfidf"]
    if (abs(tfidf_f1 - float(tfidf_reported["test_macro_f1"])) > 1e-9
            or abs(tfidf_acc - float(tfidf_reported["test_accuracy"])) > 1e-9):
        raise ValueError("TF-IDF (tfidf) CSV metrics disagree with results_component_baseline.json.")


def source_hashes(reports_dir: Path, extra_paths: tuple[tuple[str, Path], ...] = ()) -> list[tuple[str, str]]:
    root = reports_dir.parent
    frozen = _read_json(reports_dir / "frozen_test_config.json")
    prompt_rel = frozen["llm"].get("prompt_path", "prompts/component_v2.md")
    paths = [
        ("reports/frozen_test_config.json", reports_dir / "frozen_test_config.json"),
        ("reports/llm_test_lock.json", reports_dir / "llm_test_lock.json"),
        ("reports/results_llm_test.json", reports_dir / "results_llm_test.json"),
        ("reports/results_component_baseline.json", reports_dir / "results_component_baseline.json"),
        ("reports/llm_test_predictions.csv", reports_dir / "llm_test_predictions.csv"),
        ("reports/component_baseline_test_predictions.csv", reports_dir / "component_baseline_test_predictions.csv"),
        ("data/processed/issues.parquet", root / "data/processed/issues.parquet"),
        ("models/tfidf_component.joblib", root / "models/tfidf_component.joblib"),
        (prompt_rel, root / prompt_rel),
        *extra_paths,
    ]
    return [(label, _sha256(path)) for label, path in paths]


def load_component_results(reports_dir: Path) -> tuple[dict, dict, list[tuple[dict, dict]]]:
    llm = _read_json(reports_dir / "results_llm_test.json")
    if llm.get("complete") is not True:
        raise ValueError("The LLM test evaluation must be complete.")
    baseline = _read_json(reports_dir / "results_component_baseline.json")
    _verify_frozen_sources(reports_dir, llm)
    llm_rows = _read_predictions(reports_dir / "llm_test_predictions.csv")
    baseline_rows = _read_predictions(reports_dir / "component_baseline_test_predictions.csv")
    if (llm_rows.keys() != baseline_rows.keys()
            or len(llm_rows) != llm["n_test"] or len(baseline_rows) != baseline["n_test"]
            or any(row["component"] != baseline_rows[number]["component"]
                   for number, row in llm_rows.items())):
        raise ValueError("Component test issue IDs or ground-truth labels differ between artifacts.")
    pairs = [(row, baseline_rows[number]) for number, row in llm_rows.items()]
    _verify_csv_metrics(llm, baseline, pairs)
    return llm, baseline, pairs


def markdown_table(headers, rows) -> str:
    def line(row):
        cells = [" ".join(str(value).splitlines()).replace("|", r"\|") for value in row]
        return "| " + " | ".join(cells) + " |"

    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(row) for row in rows)])


def _number(value, spec=".3f") -> str:
    return format(value, spec) if value is not None else "—"


def _estimated_cost(llm: dict) -> str:
    prices = config.PRICE_PER_1M.get(llm["model"])
    if prices is None:
        return "chưa có giá"
    cost = (llm["prompt_tokens"] * prices["input"] + llm["completion_tokens"] * prices["output"]) / 1_000_000
    return f"${cost:.6f}"


def _known_human_feature_labels(issue: dict, events: list[dict]) -> bool:
    features = [label for label in issue.get("labels", []) if label.startswith("feature:")]
    if not features:
        return False
    actors = last_label_actors(events)
    return all((actor := actors.get(label)) and not actor_is_bot(actor) for label in features)


def _sensitivity_analysis(
    reports_dir: Path, llm: dict, baseline: dict, pairs: list[tuple[dict, dict]],
) -> tuple[str, tuple[tuple[str, Path], ...]]:
    raw = reports_dir.parent / "data/raw"
    issues_path = raw / "issues.jsonl"
    if not issues_path.is_file():
        return "_chưa đo (thiếu data/raw)._", ()

    snapshot = {str(issue["number"]): (issue, events) for issue, events in read_snapshot(raw)}
    extra_paths: list[tuple[str, Path]] = [("data/raw/issues.jsonl", issues_path)]
    subset = []
    for llm_row, base_row in sorted(pairs, key=lambda pair: int(pair[0]["number"])):
        number = llm_row["number"]
        if number not in snapshot:
            raise ValueError(f"Missing issue {number} in data/raw snapshot.")
        issue, events = snapshot[number]
        extra_paths.append((f"data/raw/events/{number}.json", raw / "events" / f"{number}.json"))
        if _known_human_feature_labels(issue, events):
            subset.append((llm_row, base_row))

    note = (
        "Tập con test mà mọi nhãn `feature:*` hiện tại đều có event `labeled` cuối từ actor xác nhận không phải bot: "
        f"{len(subset)}/{len(pairs)} issue."
    )
    if not subset:
        return f"{note}\n\n_Không có issue nào đạt điều kiện._", tuple(extra_paths)

    truth = [llm_row["component"] for llm_row, _ in subset]
    tfidf_pred = [base_row["pred"] for _, base_row in subset]
    llm_pred = [llm_row["llm_component"] or "no_prediction" for llm_row, _ in subset]
    rows = [
        (
            "TF-IDF + LR",
            _number(float(f1_score(truth, tfidf_pred, labels=baseline["labels"], average="macro", zero_division=0))),
            _number(float(accuracy_score(truth, tfidf_pred))),
        ),
        (
            "LLM",
            _number(float(f1_score(truth, llm_pred, labels=llm["labels"], average="macro", zero_division=0))),
            _number(float(accuracy_score(truth, llm_pred))),
        ),
    ]
    table = markdown_table(("Mô hình", "Macro-F1", "Accuracy"), rows)
    return f"{note}\n\n{table}", tuple(extra_paths)


def render_comparison(
    llm: dict, baseline: dict, misfiled_baseline: dict,
    *, sensitivity_md: str = "_chưa đo (thiếu data/raw)._", hashes: list[tuple[str, str]] | None = None,
) -> str:
    component_rows = []
    for key, name in (("majority", "Majority"), ("tfidf", "TF-IDF + LR")):
        model = baseline["results"][key]
        component_rows.append((
            name, _number(model["test_macro_f1"]), _number(model["test_accuracy"]),
            "0.0%", _number(model["test_macro_f1"]), "100.0%",
            "—", "—", _number(model["latency_ms_per_issue"]), 0, 0, "$0.000000", "—",
        ))
    component_rows.append((
        f"LLM ({llm['model']})", _number(llm["test_macro_f1"]), _number(llm["test_accuracy"]),
        _number(llm["needs_human_rate"], ".1%"), _number(llm["confident_macro_f1"]),
        _number(llm["coverage"], ".1%"), _number(llm["latency_p50_ms"]), _number(llm["latency_p95_ms"]),
        "—", llm["prompt_tokens"], llm["completion_tokens"], f"${llm['cost_usd']:.6f}",
        _estimated_cost(llm),
    ))
    component = markdown_table(
        ("Mô hình", "Macro-F1", "Accuracy", "Needs human", "Macro-F1 phần tự tin", "Coverage",
         "API p50 (ms)", "API p95 (ms)", "Trung bình cục bộ (ms/issue)", "Prompt tokens",
         "Completion tokens", "Chi phí thực trả (USD)", "Chi phí ước tính nếu trả phí (USD)"),
        component_rows,
    )
    llm_form = llm["misfiled"]
    tfidf_form = misfiled_baseline["results"]["tfidf"]
    metrics = ("precision", "recall", "f1")
    forms = markdown_table(
        ("Mô hình", "Mẫu có nhãn thật", "Dương thật", "Precision", "Recall", "F1"),
        [
            ("TF-IDF + LR", misfiled_baseline["n_test"], misfiled_baseline["n_test_positive"],
             *(_number(tfidf_form[key]) for key in metrics)),
            ("LLM", llm_form["n_test"], llm_form["n_positive"],
             *(_number(llm_form[key]) for key in metrics)),
        ],
    )
    cohort = (
        "TF-IDF dùng toàn bộ issue test có nhãn misfiled. "
        "LLM dùng các issue có nhãn misfiled trong tập test component."
    )
    if misfiled_baseline["n_test"] != llm_form["n_test"]:
        cohort = "Tập đánh giá misfiled khác nhau. " + cohort
    source_section = ""
    if hashes:
        source_section = f"## Nguồn dữ liệu (sha256)\n\n{markdown_table(('Tệp nguồn', 'SHA-256'), hashes)}\n\n"
    return (
        f"# So sánh mô hình\n\n{source_section}## Component\n\nCùng {llm['n_test']} issue test.\n\n"
        f"{component}\n\n"
        "Latency API và token tính trên các lượt HTTP ghi nhận trong lần đánh giá, "
        "kể cả retry. Các baseline cục bộ luôn đưa ra dự đoán.\n\n"
        f"## Độ nhạy theo nguồn nhãn người gắn\n\n{sensitivity_md}\n\n"
        f"## Misfiled\n\n{cohort}\n\n{forms}\n"
    )


def main(reports_dir: Path = REPORTS) -> int:
    try:
        llm, baseline, pairs = load_component_results(reports_dir)
        misfiled_path = reports_dir / "results_misfiled_baseline.json"
        misfiled = _read_json(misfiled_path)
        sensitivity_md, extra_raw = _sensitivity_analysis(reports_dir, llm, baseline, pairs)
        hashes = source_hashes(
            reports_dir,
            (("reports/results_misfiled_baseline.json", misfiled_path), *extra_raw),
        )
        report = render_comparison(llm, baseline, misfiled, sensitivity_md=sensitivity_md, hashes=hashes)
        (reports_dir / "comparison.md").write_text(report, encoding="utf-8")
    except (KeyError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
