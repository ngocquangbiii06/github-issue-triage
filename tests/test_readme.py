import json
import re

import pytest

import make_readme_tables as tables
from taxonomy import GROUP_NAMES


MARKERS = ("data", "type_finding", "taxonomy", "component_results", "misfiled_results", "shadow")
TEMPLATE = "# Fixture\n\n" + "\n\n".join(
    f"Keep this heading and trailing spaces  \n"
    f"<!-- AUTO:{name} -->\nold content\n<!-- /AUTO:{name} -->"
    for name in MARKERS
) + "\n\nKeep this footer.\n"
AUTO_CONTENT = re.compile(r"(<!-- AUTO:(\w+) -->)(.*?)(<!-- /AUTO:\2 -->)", re.DOTALL)


def write_source(root, path, content):
    source = root / path
    source.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(content, str):
        content = json.dumps(content)
    source.write_text(content, encoding="utf-8")


def read_blocks(readme):
    return {match[2]: match[3] for match in AUTO_CONTENT.finditer(readme)}


def test_updates_blocks_and_preserves_surrounding_bytes(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_bytes(TEMPLATE.replace("\n", "\r\n").encode())
    original = readme.read_bytes()
    sources = {
        "data/raw/fetch_meta.json": {"n_issues": 321, "n_prs_skipped": 43},
        "data/processed/split_meta.json": {
            "cutoff": {"created_at": "2025-01-02T03:04:05+00:00", "number": 123},
            "splits": {"dev": {"n_issues": 86, "n_with_component": 57},
                       "test": {"n_issues": 27, "n_with_component": 19}},
        },
        "reports/results_baseline.json": {
            "meta": {"n_test": 35},
            "results": {
                "template_label": {"test_macro_f1": 0.23456, "misfiled_caught": "2/12"},
                "tfidf_full": {"dev_cv_macro_f1": 0.90231, "test_accuracy": 0.87654},
            },
        },
        "reports/results_component_baseline.json": {
            "class_counts": {"dev": {"data_display": 17}, "test": {"data_display": 9}},
            "results": {"tfidf": {"test_macro_f1": 0.72941, "latency_ms_per_issue": 0.1204,
                                  "per_class": {"data_display": {"f1": 0.79987}}}},
        },
        "reports/results_misfiled_baseline.json": {
            "n_test": 64, "n_test_positive": 11,
            "results": {"tfidf": {"precision": 0.41666, "recall": 0.4545, "f1": 0.43478},
                        "never_misfiled": {"precision": 0.0, "recall": 0.0, "f1": 0.0}},
        },
        "reports/results_llm_test.json": {
            "complete": True, "n_test": 27, "test_macro_f1": 0.83123, "cost_usd": 0.0,
            "latency_p50_ms": 15.1234, "latency_p95_ms": 25.4321,
            "misfiled": {"n_positive": 7, "f1": 0.65123},
        },
        "reports/label_provenance.md": "This source should only be linked.\n",
        "reports/shadow_mode.md": "Predictions recorded for 45 issues.\nOther report text.\n",
    }
    for path, source in sources.items():
        write_source(tmp_path, path, source)

    tables.main(tmp_path)

    generated = readme.read_bytes()
    assert AUTO_CONTENT.sub(r"\1\4", generated.decode()) == AUTO_CONTENT.sub(r"\1\4", original.decode())
    assert b"\n" not in generated.replace(b"\r\n", b"")
    blocks = read_blocks(generated.decode())
    assert set(blocks) == set(MARKERS)
    assert all("old content" not in block for block in blocks.values())
    assert "321" in blocks["data"] and "86" in blocks["data"]
    assert "2025-01-02T03:04:05+00:00" in blocks["data"] and "| 57 |" in blocks["data"]
    assert "reports/label_provenance.md" in blocks["data"]
    assert "only be linked" not in blocks["data"]
    assert "0.235" in blocks["type_finding"] and "2/12" in blocks["type_finding"]
    assert "0.729" in blocks["component_results"] and "0.831" in blocks["component_results"]
    assert "| `data_display` | 17 | 9 | 0.800 |" in blocks["component_results"]
    assert "0.435" in blocks["misfiled_results"] and "0.651" in blocks["misfiled_results"]
    assert "| Never flag | 64 | 11 | 0.000 |" in blocks["misfiled_results"]
    assert "45 issues" in blocks["shadow"] and "Other report text" not in blocks["shadow"]
    assert all(f"`{group}`" in blocks["taxonomy"] for group in GROUP_NAMES)

    number_pattern = r"(?<!\w)\d+(?:\.\d+)?(?!\w)"
    source_paths = {
        "data": ("data/raw/fetch_meta.json", "data/processed/split_meta.json"),
        "type_finding": ("reports/results_baseline.json",),
        "component_results": ("reports/results_component_baseline.json", "reports/results_llm_test.json"),
        "misfiled_results": ("reports/results_misfiled_baseline.json", "reports/results_llm_test.json"),
        "shadow": ("reports/shadow_mode.md",),
        "taxonomy": (),
    }
    for name, paths in source_paths.items():
        numbers = set(re.findall(number_pattern, json.dumps([sources[path] for path in paths])))
        formatted_numbers = {f"{float(number):.3f}" for number in numbers}
        assert set(re.findall(number_pattern, blocks[name])) <= numbers | formatted_numbers

    tables.main(tmp_path)
    assert readme.read_bytes() == generated


def test_missing_reports_and_invalid_fields(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text(TEMPLATE, encoding="utf-8")
    write_source(tmp_path, "reports/results_baseline.json", {"results": {"tfidf_full": []}})
    write_source(tmp_path, "data/raw/fetch_meta.json", {})
    write_source(tmp_path, "reports/results_llm_test.json", {"complete": False, "test_macro_f1": 0.765})

    tables.main(tmp_path)

    blocks = read_blocks(readme.read_text(encoding="utf-8"))
    assert "n/a" in blocks["type_finding"]
    assert "n/a" in blocks["data"]
    assert "_Chưa đo (thiếu data/processed/split_meta.json)._" in blocks["data"]
    assert "_Chưa đo (thiếu reports/results_component_baseline.json)._" in blocks["component_results"]
    assert "_Chưa đo (thiếu reports/results_misfiled_baseline.json)._" in blocks["misfiled_results"]
    assert "_Chưa đo (thiếu reports/shadow_mode.md)._" in blocks["shadow"]
    assert "0.765" not in blocks["component_results"]
    assert "0.765" not in blocks["misfiled_results"]


def test_corrupt_json_aborts_readme_refresh(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text(TEMPLATE, encoding="utf-8")
    write_source(tmp_path, "reports/results_llm_test.json", "{incomplete JSON")
    with pytest.raises(ValueError, match="results_llm_test.json"):
        tables.main(tmp_path)
    assert readme.read_text(encoding="utf-8") == TEMPLATE


def test_render_shadow_formats_issue_count_and_pluralization():
    assert tables.render_shadow({"report": "Shadow mode: 10 issue đã dự đoán\n"}) == (
        "[Shadow mode report](reports/shadow_mode.md)\n\nPredictions recorded for 10 issues."
    )
    assert tables.render_shadow({"report": "Shadow mode: 1 issue đã dự đoán\n"}) == (
        "[Shadow mode report](reports/shadow_mode.md)\n\nPredictions recorded for 1 issue."
    )
    assert tables.render_shadow({"report": "Shadow mode: 0 issue đã dự đoán\n"}) == (
        "[Shadow mode report](reports/shadow_mode.md)\n\nPredictions recorded for 0 issues."
    )
    assert tables.render_shadow({"report": "Shadow mode summary without count\n"}) == (
        "[Shadow mode report](reports/shadow_mode.md)"
    )
