"""Generate reports/shadow_mode.md from the configured shadow database."""

import argparse
from pathlib import Path

import shadow_store

REPORT_PATH = Path("reports/shadow_mode.md")


def _agreement(metric: dict) -> str:
    rate = metric["rate"]
    value = f"{rate:.1%}" if rate is not None else "chưa có"
    return f"{value} (n={metric['n']})"


def _cell(value: object) -> str:
    if value is None:
        return "—"
    return " ".join(str(value).splitlines()).replace("|", r"\|")


def main(path: Path = REPORT_PATH, *, stdout: bool = False) -> None:
    shadow_store.init_db()
    stats = shadow_store.stats()
    recent = shadow_store.recent_runs()
    first, last = stats["first_fetched_at"], stats["last_fetched_at"]
    period = f"{first} đến {last}" if first else "chưa có"
    routes = ", ".join(f"`{route}` ({count})" for route, count in sorted(stats["route_distribution"].items()))
    lines = [
        f"Shadow mode: {stats['n_predicted_issues']} issue đã dự đoán",
        "",
        f"- Khoảng thời gian ghi nhận dự đoán thành công (UTC): {period}",
        f"- Số lượt chạy: {stats['n_runs']}",
        f"- Số bản ghi đang ở trạng thái `skipped_quota`: {stats['n_skipped_quota']}",
        (
            f"- Số issue đã kiểm tra ground truth: {stats['n_ground_truth_checked']} "
            f"(có thể chấm component: {stats['n_scorable_component']}, "
            f"có thể chấm misfiled: {stats['n_scorable_misfiled']})"
        ),
        f"- Số bản ghi theo route gồm {routes or 'chưa có dữ liệu'}",
        f"- Agreement component: {_agreement(stats['component_agreement'])}",
        f"- Agreement của `final_component` đạt {_agreement(stats['final_component_agreement'])}",
        f"- Agreement misfiled: {_agreement(stats['misfiled_agreement'])}",
        "",
        "## Lượt chạy gần nhất",
        "",
    ]
    if recent:
        lines.extend([
            "| ID | Bắt đầu (UTC) | Kết thúc (UTC) | Đã nhận | Cần dự đoán | Thành công | Bỏ qua do quota | Dùng TF-IDF do quota | Lỗi |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ])
        columns = ("run_id", "started_at", "finished_at", "n_seen", "n_new", "n_predicted",
                   "n_skipped_quota", "n_quota_fallback", "error")
        lines.extend("| " + " | ".join(_cell(run[key]) for key in columns) + " |" for run in recent)
    else:
        lines.append("chưa có")

    rendered = "\n".join(lines) + "\n"
    if stdout:
        print(rendered, end="")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=REPORT_PATH)
    parser.add_argument("--stdout", action="store_true")
    args = parser.parse_args()
    main(args.path, stdout=args.stdout)
