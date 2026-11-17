"""EDA -> reports/eda.md + reports/figures/*.png. Mọi số trong report đều tính từ data/processed.

Chạy: uv run python src/eda.py
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

REP = Path("reports")
FIG = REP / "figures"


def md_table(df: pd.DataFrame) -> str:
    return df.to_markdown() if hasattr(df, "to_markdown") else "```\n" + df.to_string() + "\n```"


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet("data/processed/issues.parquet")
    lines = ["# EDA — streamlit/streamlit closed issues", ""]
    add = lines.append

    add(f"- Số issue: **{len(df)}** (đã đóng, không tính PR)")
    add(f"- Khoảng thời gian tạo: {df.created_at.min():%Y-%m-%d} → {df.created_at.max():%Y-%m-%d}")
    cut = df[df.split == "test"].created_at.min()
    add(f"- Chia theo thời gian: dev = {(df.split == 'dev').sum()} issue tạo trước {cut:%Y-%m-%d %H:%M}, "
        f"test = {(df.split == 'test').sum()} issue mới nhất")
    ttc = (df.closed_at - df.created_at).dt.total_seconds() / 86400
    add(f"- Thời gian từ lúc tạo đến lúc đóng: median {ttc.median():.1f} ngày, p90 {ttc.quantile(.9):.1f} ngày")
    add("")

    add("## Lý do đóng")
    add(md_table(df.state_reason.value_counts().to_frame("n")))
    add("")

    add("## Nhãn mục tiêu (type cuối cùng) theo split")
    add("`None` = không có type:bug/enhancement, hoặc có cả hai → loại khỏi bài toán phân loại type.")
    add(md_table(pd.crosstab(df.split, df.target.fillna("None"), margins=True)))
    add("")

    add("## Leakage: nhãn type đến từ đâu?")
    add("Template `bug_report.yml` tự gắn `type:bug`, `feature_request.yml` tự gắn `type:enhancement`. "
        "`template_label` = nhãn type có mặt trong 120 giây đầu sau khi tạo issue.")
    add(md_table(pd.crosstab(df.template_label.fillna("None"), df.target.fillna("None"), margins=True)))
    sub = df[df.target.notna() & df.template_label.notna()]
    agree = (sub.template_label == sub.target).mean()
    add("")
    add(f"- Trong {len(sub)} issue có cả nhãn ban đầu và nhãn cuối, nhãn template **đúng {agree:.1%}** "
        f"→ chỉ {(1 - agree):.1%} bị maintainer sửa.")
    add("- Body issue chứa heading riêng của từng form (`### Steps To Reproduce` vs `### Why?`):")
    add(md_table(pd.crosstab(df.form, df.target.fillna("None"))))
    add("")
    add("⇒ Một model đọc nguyên body chỉ cần học heading là đạt điểm cao. "
        "Baseline dùng `text_clean` (title + mục Summary) để đo khả năng hiểu nội dung thật.")
    add("")

    add("## Nhãn maintainer gắn (ứng viên cho bài toán khó hơn)")
    lab = Counter(l for ls in df.labels for l in ls)
    for prefix in ("priority:", "area:", "feature:"):
        items = [(k, v) for k, v in lab.most_common() if k.startswith(prefix)]
        cover = df.labels.apply(lambda ls: any(l.startswith(prefix) for l in ls)).sum()
        add(f"- `{prefix}*`: {len(items)} nhãn khác nhau, phủ {cover}/{len(df)} issue. "
            f"Top: " + ", ".join(f"{k} ({v})" for k, v in items[:8]))
    add("")

    add("## Độ dài text")
    for col in ("text_full", "text_clean"):
        s = df[col].str.len()
        add(f"- `{col}`: median {s.median():.0f} ký tự, p90 {s.quantile(.9):.0f}")
    add("")

    # figures
    m = df.set_index("created_at").groupby([pd.Grouper(freq="ME"), "target"]).size().unstack(fill_value=0)
    m.index = [d.strftime("%Y-%m") for d in m.index]
    ax = m.plot(kind="bar", stacked=True, figsize=(11, 4), width=0.9)
    cut_pos = m.index.get_loc(cut.strftime("%Y-%m"))  # tháng chứa điểm cắt
    ax.axvline(x=cut_pos, color="k", ls="--")
    ax.set_title("Closed issues per month by final type (dashed = dev/test cut)")
    plt.tight_layout()
    plt.savefig(FIG / "issues_per_month.png", dpi=120)
    plt.close()
    add("![issues per month](figures/issues_per_month.png)")
    add("")
    add("## Lưu ý / hạn chế dữ liệu")
    add("- Chỉ lấy issue **đã đóng** → issue mới mà còn mở (thường là feature request) bị thiếu ở giai đoạn gần đây. "
        "Đây là lý do tỉ lệ enhancement trong test thấp hơn dev.")
    add("- Nhãn cuối cùng có thể vẫn sai/thiếu; ta coi nó là ground truth tốt nhất có được.")

    (REP / "eda.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
