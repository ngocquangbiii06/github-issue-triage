"""Đếm nhãn hiện tại và người gắn nhãn từ snapshot local, không gọi API.

Chạy: uv run python src/label_report.py
Output: stdout và reports/label_counts.md. Thiếu cache events thì báo lỗi,
tránh kết luận sai rằng issue không có lịch sử gắn nhãn.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

RAW = Path("data/raw")
OUT = Path("reports/label_counts.md")


def summarize(issues: list[dict], events: dict[int, list[dict]]) -> dict:
    """Đếm mỗi nhãn tối đa một lần/issue, nhưng đếm mọi lần gắn trong events.

    Chia floor(0.8*N) issue cũ nhất và phần còn lại; hòa created_at thì theo number.
    Bot được ưu tiên trước author để các nhóm không trùng nhau.
    """
    ordered = sorted(issues, key=lambda it: (datetime.fromisoformat(it["created_at"]), it["number"]))
    cut = len(ordered) * 4 // 5
    result = {
        "n_issues": len(ordered), "n_old": cut, "n_new": len(ordered) - cut,
        "oldest_created_at": ordered[0]["created_at"] if ordered else None,
        "newest_created_at": ordered[-1]["created_at"] if ordered else None,
    }
    for family in ("area", "feature"):
        prefix = family + ":"
        old, new = Counter(), Counter()
        covered, multiple = 0, 0
        actors = {"author": 0, "bot": 0, "other": 0}
        for index, it in enumerate(ordered):
            labels = {label for label in it["labels"] if label.startswith(prefix)}
            (old if index < cut else new).update(labels)
            covered += bool(labels)
            multiple += len(labels) >= 2
            for event in events[it["number"]]:
                if event["event"] != "labeled" or not event["label"].startswith(prefix):
                    continue
                actor = event.get("actor") or ""
                group = ("bot" if "bot" in actor.lower() else
                         "author" if actor and actor == it.get("user") else "other")
                actors[group] += 1
        totals = old + new
        result[family] = {
            "labels": [{"label": label, "total": totals[label], "old": old[label], "new": new[label]}
                       for label in sorted(totals, key=lambda label: (-totals[label], label))],
            "issues_with_labels": covered, "issues_with_multiple": multiple, "actors": actors,
        }
    return result


def render_markdown(summary: dict) -> str:
    lines = [
        "# Label counts — streamlit/streamlit", "",
        f"- Tổng issue: **{summary['n_issues']}**",
        f"- Khoảng thời gian tạo: {summary['oldest_created_at'] or 'N/A'} → "
        f"{summary['newest_created_at'] or 'N/A'}",
        f"- 80% cũ nhất: {summary['n_old']}; 20% mới nhất: {summary['n_new']}.",
        "- Sắp theo created_at tăng dần, hòa thì theo number; nhóm cũ lấy floor(0.8 × N).",
        "- Bảng nhãn đếm nhãn hiện tại, mỗi nhãn tối đa một lần trên mỗi issue.", "",
    ]
    for family in ("area", "feature"):
        counts = summary[family]
        lines.extend([
            f"## {family}:*" + (" (top 15)" if family == "feature" else ""), "",
            f"- Issue có ≥1 nhãn {family}: {counts['issues_with_labels']}/{summary['n_issues']}",
            f"- Issue có ≥2 nhãn {family}: {counts['issues_with_multiple']}/{summary['n_issues']}",
            "- Độ phủ tính trên toàn bộ nhãn của nhóm, kể cả ngoài top 15.", "",
            "| Nhãn | Tổng issue | 80% cũ nhất | 20% mới nhất |",
            "|---|---:|---:|---:|",
        ])
        rows = counts["labels"][:15] if family == "feature" else counts["labels"]
        for row in rows:
            label = row["label"].replace("|", "\\|")
            lines.append(f"| {label} | {row['total']} | {row['old']} | {row['new']} |")
        lines.extend([
            "", "### Ai gắn nhãn?", "",
            "Đếm sự kiện labeled (kể cả nhãn đã bị gỡ), không đếm unlabeled. "
            "bot: login chứa 'bot' (không phân biệt hoa/thường, ưu tiên trước author); "
            "author: actor là tác giả issue; other: người còn lại (kể cả actor không còn thông tin). "
            "other không xác nhận quyền maintainer.", "",
            "| Nhóm | Số lần gắn nhãn |", "|---|---:|",
        ])
        lines.extend(f"| {group} | {count} |" for group, count in counts["actors"].items())
        lines.append("")
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # console Windows mặc định cp1252
    with (RAW / "issues.jsonl").open(encoding="utf-8") as stream:
        issues = [json.loads(line) for line in stream if line.strip()]
    events = {
        it["number"]: json.loads((RAW / "events" / f"{it['number']}.json").read_text(encoding="utf-8"))
        for it in issues
    }
    markdown = render_markdown(summarize(issues, events))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(markdown, encoding="utf-8")
    print(markdown)


if __name__ == "__main__":
    main()
