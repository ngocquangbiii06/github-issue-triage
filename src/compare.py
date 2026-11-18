"""Generate a Markdown comparison from the completed test artifacts."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import config

REPORTS = config.ROOT / "reports"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_predictions(path: Path) -> dict[str, dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = {}
        for row in csv.DictReader(handle):
            number = row["number"]
            if number in rows:
                raise ValueError(f"Duplicate issue {number} in {path.name}.")
            rows[number] = row
        return rows


def load_component_results(reports_dir: Path) -> tuple[dict, dict, list[tuple[dict, dict]]]:
    llm = _read_json(reports_dir / "results_llm_test.json")
    if llm.get("complete") is not True:
        raise ValueError("The LLM test evaluation must be complete.")
    baseline = _read_json(reports_dir / "results_component_baseline.json")
    llm_rows = _read_predictions(reports_dir / "llm_test_predictions.csv")
    baseline_rows = _read_predictions(reports_dir / "component_baseline_test_predictions.csv")
    if (llm_rows.keys() != baseline_rows.keys()
            or len(llm_rows) != llm["n_test"] or len(baseline_rows) != baseline["n_test"]
            or any(row["component"] != baseline_rows[number]["component"]
                   for number, row in llm_rows.items())):
        raise ValueError("Component test issue IDs or ground-truth labels differ between artifacts.")
    pairs = [(row, baseline_rows[number]) for number, row in llm_rows.items()]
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


def render_comparison(llm: dict, baseline: dict, misfiled_baseline: dict) -> str:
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
    return (
        f"# So sánh mô hình\n\n## Component\n\nCùng {llm['n_test']} issue test.\n\n"
        f"{component}\n\n"
        "Latency API và token tính trên các lượt HTTP ghi nhận trong lần đánh giá, "
        "kể cả retry. Các baseline cục bộ luôn đưa ra dự đoán.\n\n"
        f"## Misfiled\n\n{cohort}\n\n{forms}\n"
    )


def main(reports_dir: Path = REPORTS) -> int:
    try:
        llm, baseline, _ = load_component_results(reports_dir)
        misfiled = _read_json(reports_dir / "results_misfiled_baseline.json")
        report = render_comparison(llm, baseline, misfiled)
        (reports_dir / "comparison.md").write_text(report, encoding="utf-8")
    except (KeyError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
