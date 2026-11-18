"""Dựng dataset từ data/raw -> data/processed/issues.parquet, chia dev/test theo thời gian.

Cột chính:
  target           : nhãn type cuối sau khi lọc bot: 'bug' | 'enhancement' | None
  template_label   : nhãn type được gắn trong 120s đầu (do template form tự gắn): 'bug' | 'enhancement' | None
  form             : form người báo dùng, đoán từ heading body: 'bug_form' | 'feature_form' | 'other'
  text_full        : title + body gốc  (CÓ heading template -> lộ nhãn)
  text_clean       : title + nội dung mục Summary (mục chung của cả 2 form) -> không lộ cấu trúc form
  text_component   : title + nội dung body đã bỏ heading, checklist và thông tin debug
  bot_labels       : nhãn hiện tại có event labeled cuối do bot thực hiện
  human_feature_labels : nhãn feature hiện tại sau khi lọc bot
  component        : nhóm thành phần theo taxonomy
  misfiled         : template_label khác target, nếu biết cả hai
  split            : 'dev' (80% cũ nhất) | 'test' (20% mới nhất)

Chạy: uv run python src/build_dataset.py
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from taxonomy import group_of

RAW = Path("data/raw")
OUT = Path("data/processed")
INIT_WINDOW_S = 120

BUG_HEADINGS = ("### Steps To Reproduce", "### Expected Behavior", "### Current Behavior", "### Is this a regression?")
FEAT_HEADINGS = ("### Why?", "### How?")
SECTION_RE = re.compile(r"^### (.+?)\s*$", re.M)
CHECKLIST_RE = re.compile(r"^[ \t]*-[ \t]+\[[ xX]\].*$", re.M)
SKIP_COMPONENT_SECTIONS = {"checklist", "debug info", "is this a regression?"}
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


def section_parts(body: str) -> tuple[str, list[tuple[str, str]]]:
    parts = SECTION_RE.split(body)
    return parts[0], [(heading.strip(), content.strip())
                      for heading, content in zip(parts[1::2], parts[2::2])]


def sections(body: str) -> dict[str, str]:
    _, named_sections = section_parts(body)
    return dict(named_sections)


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


def component_text(title: str, body: str | None, max_chars: int = 3000) -> str:
    preamble, named_sections = section_parts(body or "")
    content = [preamble.strip()]
    content.extend(text for heading, text in named_sections
                   if heading.casefold() not in SKIP_COMPONENT_SECTIONS)
    body_text = CHECKLIST_RE.sub("", "\n\n".join(filter(None, content)))
    body_text = body_text.replace("_No response_", "").strip()
    return f"{title}\n\n{body_text}"[:max_chars]


def actor_is_bot(actor: str | None) -> bool:
    return "bot" in (actor or "").casefold()


def chronological_events(events: list[dict]) -> list[dict]:
    # Stable sort preserves the API order when event timestamps match.
    return sorted(events, key=lambda event: datetime.fromisoformat(event["created_at"]))


def last_label_actors(events: list[dict]) -> dict[str, str | None]:
    return {event["label"]: event.get("actor") for event in chronological_events(events)
            if event["event"] == "labeled"}


def initial_type(issue: dict, events: list[dict]) -> str | None:
    t0 = pd.Timestamp(issue["created_at"])
    init = {e["label"] for e in events
            if e["event"] == "labeled" and e["label"] in TYPE_MAP
            and (pd.Timestamp(e["created_at"]) - t0).total_seconds() < INIT_WINDOW_S}
    return type_of(init)


def read_snapshot(raw: Path):
    with (raw / "issues.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                issue = json.loads(line)
                path = raw / "events" / f"{issue['number']}.json"
                yield issue, json.loads(path.read_text(encoding="utf-8"))


def issue_order(issue: dict) -> tuple[datetime, int]:
    return datetime.fromisoformat(issue["created_at"]), issue["number"]


def dev_size(n_issues: int) -> int:
    return 4 * n_issues // 5


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for it, ev in sorted(read_snapshot(RAW), key=lambda item: issue_order(item[0])):
        body = it["body"] or ""
        actors = last_label_actors(ev)
        bot_labels = [label for label in it["labels"] if actor_is_bot(actors.get(label))]
        # Missing actors are retained under the snapshot's bot-exclusion rule.
        nonbot_labels = [label for label in it["labels"] if label not in bot_labels]
        human_feature_labels = [label for label in nonbot_labels if label.startswith("feature:")]
        target = type_of(nonbot_labels)
        template_label = initial_type(it, ev)
        rows.append({
            "number": it["number"],
            "url": it["html_url"],
            "created_at": pd.Timestamp(it["created_at"]),
            "closed_at": pd.Timestamp(it["closed_at"]),
            "state_reason": it["state_reason"],
            "author_association": it["author_association"],
            "comments": it["comments"],
            "labels": it["labels"],
            "target": target,
            "template_label": template_label,
            "form": detect_form(body),
            "priority": next((l.split(":")[1] for l in it["labels"] if l.startswith("priority:")), None),
            "title": it["title"],
            "text_full": f"{it['title']}\n\n{body}",
            "text_clean": clean_text(it["title"], body),
            "human_feature_labels": human_feature_labels,
            "bot_labels": bot_labels,
            "component": group_of(human_feature_labels),
            "text_component": component_text(it["title"], body),
            "misfiled": template_label != target if template_label and target else None,
        })
    if not rows:
        raise ValueError("No issues found in the local snapshot")
    df = pd.DataFrame(rows)
    cut = dev_size(len(df))
    df["split"] = ["dev"] * cut + ["test"] * (len(df) - cut)
    meta = {
        "cutoff": {"created_at": df.loc[cut, "created_at"].isoformat(),
                   "number": int(df.loc[cut, "number"])},
        "splits": {
            split: {"n_issues": len(subset), "n_with_component": int(subset.component.notna().sum())}
            for split, subset in (("dev", df.iloc[:cut]), ("test", df.iloc[cut:]))
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT / "issues.parquet", index=False)
    (OUT / "split_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    print(f"{len(df)} issue. Tập test bắt đầu ở {df.loc[cut, 'created_at']} (#{df.loc[cut, 'number']}).")
    print(df.groupby("split")["target"].value_counts(dropna=False).unstack())


if __name__ == "__main__":
    main()
