"""List component test errors and confusion matrices from saved predictions."""
from __future__ import annotations

import sys
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

from compare import REPORTS, load_component_results, markdown_table, source_hashes


def _plain_text(value: str) -> str:
    return escape(value).translate(str.maketrans({char: "\\" + char for char in "\\`*_[]!~"}))


def _issue_link(row: dict) -> str:
    number = row["number"]
    url = row["url"]
    if number.isdecimal() and urlsplit(url).scheme in ("http", "https"):
        return f"[#{number}](<{quote(url, safe=':/?&=%#@+')}>)"
    return _plain_text(f"#{number}")


def _confusion(matrix, labels, columns) -> str:
    return markdown_table(("Thật / Dự đoán", *columns),
                          [(label, *row) for label, row in zip(labels, matrix)])


def render_error_analysis(
    llm: dict, baseline: dict, pairs: list[tuple[dict, dict]],
    hashes: list[tuple[str, str]] | None = None,
) -> str:
    llm_confusion = _confusion(llm["confusion_matrix"], llm["labels"], llm["confusion_columns"])
    tfidf_confusion = _confusion(baseline["results"]["tfidf"]["confusion_matrix"],
                                baseline["labels"], baseline["labels"])
    headers = ("Issue", "Tiêu đề", "Nhãn thật", "LLM", "TF-IDF", "Confidence", "Reason")
    llm_errors, shared_errors = [], []
    for llm_row, baseline_row in pairs:
        truth, prediction = llm_row["component"], llm_row["llm_component"]
        if prediction == truth:
            continue
        tfidf = baseline_row["pred"]
        row = (
            _issue_link(llm_row), _plain_text(llm_row["title"]), truth, prediction or "—",
            tfidf, llm_row["confidence"] or "—", _plain_text(llm_row["reason"]),
        )
        llm_errors.append(row)
        if tfidf != truth:
            shared_errors.append(row)
    source_section = ""
    if hashes:
        source_section = f"## Nguồn dữ liệu (sha256)\n\n{markdown_table(('Tệp nguồn', 'SHA-256'), hashes)}\n\n"
    return (
        f"# Phân tích lỗi component\n\n{source_section}"
        f"## Ma trận nhầm lẫn LLM\n\n{llm_confusion}\n\n"
        f"## Ma trận nhầm lẫn TF-IDF\n\n{tfidf_confusion}\n\n"
        f"## Các ca LLM sai\n\n{markdown_table(headers, llm_errors)}\n\n"
        f"## Cả hai mô hình cùng sai\n\n{markdown_table(headers, shared_errors)}\n\n"
        "## Nhận xét (người review viết)\n"
    )


def main(reports_dir: Path = REPORTS) -> int:
    try:
        llm, baseline, pairs = load_component_results(reports_dir)
        report = render_error_analysis(llm, baseline, pairs, hashes=source_hashes(reports_dir))
        notes = reports_dir / "error_analysis_notes.md"
        if notes.is_file():
            # Hand-written reviewer commentary lives in its own file so regenerating keeps it.
            report += "\n" + notes.read_text(encoding="utf-8").strip() + "\n"
        (reports_dir / "error_analysis.md").write_text(report, encoding="utf-8")
    except (KeyError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
