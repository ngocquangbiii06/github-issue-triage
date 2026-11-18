"""Báo cáo nguồn gốc nhãn và phân bố component từ snapshot local."""
from __future__ import annotations

import sys
from pathlib import Path

from build_dataset import RAW, actor_is_bot, chronological_events, dev_size, issue_order, read_snapshot
from taxonomy import GROUP_NAMES, group_of

OUT = Path("reports/label_provenance.md")
FAMILIES = ("type", "feature", "area")
COMPONENTS = [*GROUP_NAMES, "multi", "other", None]


def summarize(issues: list[dict], events: dict[int, list[dict]]) -> dict:
    families = {
        family: dict.fromkeys(
            ("final_human", "final_bot", "final_unknown", "bot_labeled", "human_removed_bot"), 0
        )
        for family in FAMILIES
    }
    components = {component: {"dev": 0, "test": 0} for component in COMPONENTS}
    issues_with_ai_review = 0
    cut = dev_size(len(issues))
    for index, issue in enumerate(sorted(issues, key=issue_order)):
        history = chronological_events(events[issue["number"]])
        last_actor = {}
        active_bot_labels = set()
        issues_with_ai_review += "ai-review" in issue["labels"] or any(
            event["label"] == "ai-review" for event in history
        )
        for event in history:
            label = event["label"]
            family, separator, _ = label.partition(":")
            if not separator or family not in families:
                continue
            actor = event.get("actor")
            bot = actor_is_bot(actor)
            if event["event"] == "labeled":
                last_actor[label] = actor
                if bot:
                    active_bot_labels.add(label)
                    families[family]["bot_labeled"] += 1
                else:
                    active_bot_labels.discard(label)
            elif event["event"] == "unlabeled":
                if actor and not bot and label in active_bot_labels:
                    families[family]["human_removed_bot"] += 1
                active_bot_labels.discard(label)

        nonbot_features = []
        for label in dict.fromkeys(issue["labels"]):
            family, separator, _ = label.partition(":")
            if not separator or family not in families:
                continue
            actor = last_actor.get(label)
            if actor_is_bot(actor):
                families[family]["final_bot"] += 1
            else:
                provenance = "final_human" if actor else "final_unknown"
                families[family][provenance] += 1
                if family == "feature":
                    nonbot_features.append(label)
        split = "dev" if index < cut else "test"
        components[group_of(nonbot_features)][split] += 1
    return {"families": families, "components": components, "issues_with_ai_review": issues_with_ai_review}


def render_markdown(summary: dict) -> str:
    lines = [
        "# Nguồn gốc nhãn Streamlit", "",
        f"Số issue từng có nhãn `ai-review` là **{summary['issues_with_ai_review']}**.", "",
        "Nguồn gốc mỗi nhãn hiện tại lấy từ event `labeled` cuối cùng của nhãn đó. "
        "Login chứa `bot` được tính là bot. Dataset loại nhãn xác định được là do bot gắn "
        "và giữ nhãn thiếu event hoặc thiếu actor.",
        "",
        "| Họ nhãn | Cuối do người gắn | Cuối do bot gắn | Cuối chưa rõ | Lượt bot gắn | Lượt người gỡ nhãn bot |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for family, counts in summary["families"].items():
        lines.append(f"| `{family}:` | {counts['final_human']} | {counts['final_bot']} | "
                     f"{counts['final_unknown']} | {counts['bot_labeled']} | {counts['human_removed_bot']} |")
    lines.extend([
        "", "## Phân bố component", "",
        "| Component | Dev | Test |", "|---|---:|---:|",
    ])
    for component, counts in summary["components"].items():
        name = f"`{component}`" if component is not None else "Thiếu nhãn component"
        lines.append(f"| {name} | {counts['dev']} | {counts['test']} |")
    return "\n".join(lines) + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    issues = []
    events = {}
    for issue, history in read_snapshot(RAW):
        issues.append(issue)
        events[issue["number"]] = history
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render_markdown(summarize(issues, events)), encoding="utf-8")
    print(f"Đã ghi báo cáo vào {OUT}")


if __name__ == "__main__":
    main()
