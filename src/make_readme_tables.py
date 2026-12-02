"""Refresh README measurement blocks from local artifacts with no network calls."""

import json
import math
import re
from pathlib import Path

from taxonomy import GROUP_DESCRIPTIONS


FETCH = "data/raw/fetch_meta.json"
SPLIT = "data/processed/split_meta.json"
TYPE = "reports/results_baseline.json"
COMPONENT = "reports/results_component_baseline.json"
MISFILED = "reports/results_misfiled_baseline.json"
LLM = "reports/results_llm_test.json"
PROVENANCE = "reports/label_provenance.md"
SHADOW = "reports/shadow_mode.md"
FIGURES = {
    "component_split.png": "Component split",
    "label_provenance.png": "Label provenance",
    "confusion_tfidf.png": "TF-IDF confusion matrix",
    "confusion_llm.png": "LLM confusion matrix",
    "dev_prompt_runs.png": "Dev prompt runs",
}

AUTO_BLOCK = re.compile(
    r"(<!-- AUTO:(\w+) -->)(.*?)(<!-- /AUTO:\2 -->)", re.DOTALL
)
ISSUE_COUNT = re.compile(r"\b(\d+(?:[.,]\d{3})*)[ \t]+issues?\b", re.IGNORECASE)


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _read_text(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None


def _read_json(path):
    try:
        text = _read_text(path)
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8 in {path.name}: {exc}") from exc
    if text is None:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path.name}.")
    return data


def _missing(path):
    return f"_Chưa đo (thiếu {path})._"


def _cell(value):
    if isinstance(value, float) and math.isfinite(value):
        return f"{value:.3f}"
    if type(value) is int:
        return str(value)
    if isinstance(value, str) and value.strip():
        return " ".join(value.splitlines()).replace("|", r"\|")
    return "n/a"


def _table(headers, rows):
    lines = [headers, ("---",) * len(headers), *rows]
    return "\n".join(f"| {' | '.join(map(_cell, row))} |" for row in lines)


def render_data(data):
    """Expect fetch metadata from fetch_issues and split metadata with
    cutoff.created_at and splits.{dev,test}.{n_issues,n_with_component}.
    has_provenance indicates whether the Markdown report can be linked.
    """
    rows, sections = [], []
    fetch, split = data.get("fetch"), data.get("split")
    if fetch is None:
        sections.append(_missing(FETCH))
    else:
        rows.extend((
            ("Closed issues fetched", fetch.get("n_issues")),
            ("Pull requests skipped", fetch.get("n_prs_skipped")),
            ("Earliest issue created", fetch.get("oldest_created_at")),
            ("Latest issue created", fetch.get("newest_created_at")),
        ))
    if split is None:
        sections.append(_missing(SPLIT))
    else:
        cutoff = _mapping(split.get("cutoff"))
        splits = _mapping(split.get("splits"))
        rows.append(("Test cutoff (UTC)", cutoff.get("created_at")))
        for name in ("dev", "test"):
            subset = _mapping(splits.get(name))
            rows.extend((
                (f"{name.title()} issues", subset.get("n_issues")),
                (f"{name.title()} issues with a component label", subset.get("n_with_component")),
            ))
    if rows:
        sections.insert(0, _table(("Dataset", "Value"), rows))
    if data.get("has_provenance"):
        sections.append(f"[Label provenance report]({PROVENANCE})")
    else:
        sections.append(_missing(PROVENANCE))
    return "\n\n".join(sections)


def render_type_finding(data):
    """Render the historical baseline's meta and results objects."""
    if data is None:
        return _missing(TYPE)
    results = _mapping(data.get("results"))
    rows = []
    for key, label in (
        ("majority", "Always predict bug"), ("template_label", "Use the form label"),
        ("tfidf_full", "TF-IDF + LR, full text"), ("tfidf_clean", "TF-IDF + LR, title and summary"),
    ):
        model = _mapping(results.get(key))
        rows.append((label, model.get("dev_cv_macro_f1"), model.get("test_macro_f1"),
                     model.get("test_accuracy"), model.get("misfiled_caught")))
    meta = _mapping(data.get("meta"))
    table = _table(("Historical model", "Dev CV macro-F1", "Test macro-F1", "Test accuracy", "Misfiled caught"), rows)
    return f"Historical test issues: {_cell(meta.get('n_test'))}.\n\n{table}"


def _llm_status(llm):
    if llm is None:
        return _missing(LLM)
    if llm.get("complete") is not True:
        return "_Chưa đo (kết quả test LLM chưa hoàn tất)._"
    return ""


def _report_fields(report, fields):
    return tuple(report.get(field) for field in fields)


def render_component_results(data):
    """Read the baseline's class_counts.{dev,test} and results.{majority,tfidf}.
    Assume flat LLM keys complete, n_test, test_macro_f1, test_accuracy,
    latency_p50_ms, latency_p95_ms, cost_usd and per_class (group -> {f1}).
    """
    baseline, llm = data.get("baseline"), data.get("llm")
    sections, rows = [], []
    counts, tfidf_classes, llm_classes = {}, {}, {}
    fields = ("dev_cv_macro_f1", "test_macro_f1", "test_accuracy", "latency_ms_per_issue",
              "latency_p50_ms", "latency_p95_ms", "cost_usd")
    if baseline is None:
        sections.append(_missing(COMPONENT))
    else:
        results = _mapping(baseline.get("results"))
        counts = _mapping(baseline.get("class_counts"))
        tfidf_classes = _mapping(_mapping(results.get("tfidf")).get("per_class"))
        for key, label in (("majority", "Majority"), ("tfidf", "TF-IDF + LR")):
            model = _mapping(results.get(key))
            rows.append((label, baseline.get("n_test"), *_report_fields(model, fields)))
    status = _llm_status(llm)
    if status:
        sections.append(status)
    else:
        rows.append(("Groq LLM", llm.get("n_test"), *_report_fields(llm, fields)))
        llm_classes = _mapping(llm.get("per_class"))
    if rows:
        sections.append(_table(("Model", "Test issues", "Dev CV macro-F1", "Test macro-F1", "Test accuracy",
                                "Local mean (ms/issue)", "API p50 (ms)", "API p95 (ms)", "Cost (USD)"), rows))
    if counts or tfidf_classes or llm_classes:
        dev = _mapping(counts.get("dev"))
        test = _mapping(counts.get("test"))
        class_rows = [
            (f"`{group}`", dev.get(group), test.get(group), _mapping(tfidf_classes.get(group)).get("f1"),
             _mapping(llm_classes.get(group)).get("f1"))
            for group in GROUP_DESCRIPTIONS
        ]
        sections.append(_table(("Component group", "Baseline dev", "Baseline test", "TF-IDF F1", "LLM F1"), class_rows))
    return "\n\n".join(sections)


def render_misfiled_results(data):
    """Read baseline n_test, n_test_positive and results.{never_misfiled,tfidf}.
    Assume LLM misfiled.{n_test,n_positive,precision,recall,f1} for its
    component-test subset.
    """
    baseline, llm = data.get("baseline"), data.get("llm")
    sections, rows = [], []
    fields = ("precision", "recall", "f1")
    if baseline is None:
        sections.append(_missing(MISFILED))
    else:
        results = _mapping(baseline.get("results"))
        for key, label in (("never_misfiled", "Never flag"), ("tfidf", "TF-IDF + LR")):
            model = _mapping(results.get(key))
            rows.append((label, baseline.get("n_test"), baseline.get("n_test_positive"), *_report_fields(model, fields)))
    status = _llm_status(llm)
    if status:
        sections.append(status)
    else:
        metrics = _mapping(llm.get("misfiled"))
        rows.append(("Groq LLM", metrics.get("n_test"), metrics.get("n_positive"), *_report_fields(metrics, fields)))
    if rows:
        sections.append(_table(("Model", "Test issues", "Actual positives", "Precision", "Recall", "F1"), rows))
    return "\n\n".join(sections)


def render_taxonomy(groups):
    """Render component descriptions from taxonomy.GROUP_DESCRIPTIONS."""
    return _table(("Component group", "Includes"), [(f"`{group}`", description) for group, description in groups.items()])


def render_shadow(data):
    """Expect report to contain Markdown with an optional count such as 'N issues'."""
    report = data.get("report")
    if report is None:
        return _missing(SHADOW)
    link = f"[Shadow mode report]({SHADOW})"
    match = ISSUE_COUNT.search(report)
    if not match:
        return link
    count = match.group(1)
    noun = "issue" if count == "1" else "issues"
    return f"{link}\n\nPredictions recorded for {count} {noun}."


def render_figures(root, llm=None):
    if llm is None:
        llm = _read_json(root / LLM)
    llm_complete = isinstance(llm, dict) and llm.get("complete") is True
    return "\n\n".join(
        f"![{alt}](reports/figures/{name})"
        for name, alt in FIGURES.items()
        if (name != "confusion_llm.png" or llm_complete) and (root / "reports/figures" / name).is_file()
    )


def main(root=None):
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    llm = _read_json(root / LLM)
    blocks = {
        "data": render_data({"fetch": _read_json(root / FETCH), "split": _read_json(root / SPLIT),
                             "has_provenance": (root / PROVENANCE).is_file()}),
        "type_finding": render_type_finding(_read_json(root / TYPE)),
        "taxonomy": render_taxonomy(GROUP_DESCRIPTIONS),
        "component_results": render_component_results({"baseline": _read_json(root / COMPONENT), "llm": llm}),
        "misfiled_results": render_misfiled_results({"baseline": _read_json(root / MISFILED), "llm": llm}),
        "figures": render_figures(root, llm),
        "shadow": render_shadow({"report": _read_text(root / SHADOW)}),
    }
    readme = root / "README.md"
    original = readme.read_bytes().decode("utf-8")
    first_newline = re.search(r"\r?\n", original)

    def replace(match):
        begin, name, previous, end = match.groups()
        if name not in blocks:
            return match[0]
        block_newline = re.search(r"\r?\n", previous) or first_newline
        newline = block_newline[0] if block_newline else "\n"
        return newline.join((begin, blocks[name].replace("\n", newline), end))

    updated = AUTO_BLOCK.sub(replace, original)
    if updated != original:
        readme.write_bytes(updated.encode("utf-8"))


if __name__ == "__main__":
    main()
