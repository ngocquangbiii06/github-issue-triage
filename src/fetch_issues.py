"""Lấy N issue đã đóng gần nhất của streamlit/streamlit (bỏ PR) + lịch sử gắn nhãn.

Chạy:  uv run python src/fetch_issues.py --n 1000
Output:
  data/raw/issues.jsonl   — mỗi dòng 1 issue (raw fields cần thiết)
  data/raw/events/<n>.json — events labeled/unlabeled của issue đó (cache, chạy lại không gọi API lại)
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from github_client import GitHub

REPO = "streamlit/streamlit"
RAW = Path("data/raw")
KEEP = ["number", "title", "body", "created_at", "closed_at", "updated_at", "state_reason",
        "author_association", "comments", "html_url"]


def slim(issue: dict) -> dict:
    out = {k: issue.get(k) for k in KEEP}
    out["user"] = (issue.get("user") or {}).get("login")
    out["user_type"] = (issue.get("user") or {}).get("type")
    out["labels"] = [l["name"] for l in issue.get("labels", [])]
    return out


def fetch_issues(gh: GitHub, n: int) -> list[dict]:
    issues, prs_skipped = [], 0
    params = {"state": "closed", "sort": "created", "direction": "desc"}
    for item in gh.paginate(f"/repos/{REPO}/issues", params):
        if "pull_request" in item:  # endpoint /issues trả cả PR -> bỏ
            prs_skipped += 1
            continue
        issues.append(slim(item))
        if len(issues) % 200 == 0:
            print(f"  {len(issues)} issues (skipped {prs_skipped} PRs)")
        if len(issues) >= n:
            break
    print(f"Fetched {len(issues)} issues, skipped {prs_skipped} PRs")
    return issues


def fetch_label_events(gh: GitHub, number: int) -> list[dict]:
    path = RAW / "events" / f"{number}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    evs = []
    for e in gh.paginate(f"/repos/{REPO}/issues/{number}/events"):
        if e.get("event") in ("labeled", "unlabeled"):
            evs.append({
                "event": e["event"],
                "label": e["label"]["name"],
                "actor": (e.get("actor") or {}).get("login"),
                "created_at": e["created_at"],
            })
    path.write_text(json.dumps(evs), encoding="utf-8")
    return evs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    (RAW / "events").mkdir(parents=True, exist_ok=True)
    gh = GitHub()
    issues = fetch_issues(gh, args.n)
    with open(RAW / "issues.jsonl", "w", encoding="utf-8") as f:
        for it in issues:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")

    print("Fetching label events ...")
    with ThreadPoolExecutor(args.workers) as ex:  # ít worker để tránh secondary rate limit
        for i, _ in enumerate(ex.map(lambda it: fetch_label_events(gh, it["number"]), issues), 1):
            if i % 100 == 0:
                print(f"  events {i}/{len(issues)}")
    print("Done.")


if __name__ == "__main__":
    main()
