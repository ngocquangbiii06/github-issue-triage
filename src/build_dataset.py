"""Dựng dataset từ data/raw -> data/processed/issues.parquet, chia dev/test theo thời gian.

Cột chính:
  target           : nhãn type CUỐI CÙNG (sau khi maintainer xử lý): 'bug' | 'enhancement' | None
  template_label   : nhãn type được gắn trong 120s đầu (do template form tự gắn): 'bug' | 'enhancement' | None
  form             : form người báo dùng, đoán từ heading body: 'bug_form' | 'feature_form' | 'other'
  text_full        : title + body gốc  (CÓ heading template -> lộ nhãn)
  text_clean       : title + nội dung mục Summary (mục chung của cả 2 form) -> không lộ cấu trúc form
  split            : 'dev' (80% cũ nhất) | 'test' (20% mới nhất)

Chạy: uv run python src/build_dataset.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

RAW = Path("data/raw")
OUT = Path("data/processed")
TEST_FRAC = 0.20
INIT_WINDOW_S = 120

BUG_HEADINGS = ("### Steps To Reproduce", "### Expected Behavior", "### Current Behavior", "### Is this a regression?")
FEAT_HEADINGS = ("### Why?", "### How?")
SECTION_RE = re.compile(r"^### (.+?)\s*$", re.M)
TYPE_MAP = {"type:bug": "bug", "type:enhancement": "enhancement"}


def type_of(labels) -> str | None:
    t = {TYPE_MAP[l] for l in labels if l in TYPE_MAP}
    return t.pop() if len(t) == 1 else None  # 0 hoặc 2 nhãn -> loại khỏi bài toán type


def detect_form(body: str) -> str:
    if any(h in body for h in BUG_HEADINGS):
        return "bug_form"
    if any(h in body for h in FEAT_HEADINGS):
        return "feature_form"
    return "other"


def sections(body: str) -> dict[str, str]:
    parts = SECTION_RE.split(body)
    # parts = [preamble, h1, c1, h2, c2, ...]
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def clean_text(title: str, body: str, max_chars: int = 2000) -> str:
    secs = sections(body)
    if "Summary" in secs:
        content = secs["Summary"]
    elif secs:  # có heading lạ -> bỏ hết heading, giữ nội dung
        content = "\n".join(secs.values())
    else:
        content = body
    content = re.sub(r"_No response_", "", content)
    return f"{title}\n\n{content.strip()}"[:max_chars]


def initial_type(issue: dict, events: list[dict]) -> str | None:
    t0 = pd.Timestamp(issue["created_at"])
    init = {e["label"] for e in events
            if e["event"] == "labeled" and e["label"] in TYPE_MAP
            and (pd.Timestamp(e["created_at"]) - t0).total_seconds() < INIT_WINDOW_S}
    return type_of(init)


def main():
    rows = []
    for line in open(RAW / "issues.jsonl", encoding="utf-8"):
        it = json.loads(line)
        ev = json.loads((RAW / "events" / f"{it['number']}.json").read_text(encoding="utf-8"))
        body = it["body"] or ""
        rows.append({
            "number": it["number"],
            "url": it["html_url"],
            "created_at": pd.Timestamp(it["created_at"]),
            "closed_at": pd.Timestamp(it["closed_at"]),
            "state_reason": it["state_reason"],
            "author_association": it["author_association"],
            "comments": it["comments"],
            "labels": it["labels"],
            "target": type_of(it["labels"]),
            "template_label": initial_type(it, ev),
            "form": detect_form(body),
            "priority": next((l.split(":")[1] for l in it["labels"] if l.startswith("priority:")), None),
            "title": it["title"],
            "text_full": f"{it['title']}\n\n{body}",
            "text_clean": clean_text(it["title"], body),
        })
    df = pd.DataFrame(rows).sort_values("created_at").reset_index(drop=True)
    cut = int(len(df) * (1 - TEST_FRAC))
    df["split"] = ["dev"] * cut + ["test"] * (len(df) - cut)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT / "issues.parquet", index=False)

    print(f"{len(df)} issues; test starts at {df.loc[cut, 'created_at']}")
    print(df.groupby("split")["target"].value_counts(dropna=False).unstack())


if __name__ == "__main__":
    main()
