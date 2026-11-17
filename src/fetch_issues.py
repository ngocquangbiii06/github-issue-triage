"""Lấy N issue đã đóng gần nhất của streamlit/streamlit (bỏ PR) + lịch sử gắn nhãn.

Chạy:  uv run python src/fetch_issues.py --n 3000
Output:
  data/raw/issues.jsonl   — mỗi dòng 1 issue (raw fields cần thiết)
  data/raw/events/<n>.json — events labeled/unlabeled của issue đó (cache, chạy lại không gọi API lại)
  data/raw/fetch_meta.json — metadata của lần lấy danh sách issue
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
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


def is_issue(item: dict) -> bool:
    """Endpoint /issues trả cả PR, kể cả khi giá trị pull_request rỗng."""
    return "pull_request" not in item


def fetch_issues(gh: GitHub, n: int, *, stats: dict | None = None) -> list[dict]:
    if n <= 0:
        raise ValueError("n must be positive")
    issues = []
    counts = {"n_prs_skipped": 0, "pages_fetched": 0}
    params = {"state": "closed", "sort": "created", "direction": "desc", "per_page": 100}
    url = f"/repos/{REPO}/issues"
    # Duyệt theo trang để đếm đúng cả trang chỉ chứa PR và trang cuối lấy dở.
    while url and len(issues) < n:
        response = gh.get(url, params=params)
        counts["pages_fetched"] += 1
        for item in response.json():
            if not is_issue(item):
                counts["n_prs_skipped"] += 1
                continue
            issues.append(slim(item))
            if len(issues) >= n:
                break
        url = response.links.get("next", {}).get("url")
        params = None
    if stats is not None:
        stats.update(counts)
    print(f"Fetched {len(issues)} issues, skipped {counts['n_prs_skipped']} PRs")
    return issues


def extract_label_events(events) -> list[dict]:
    """Chuẩn hóa events API, không I/O và không sửa dữ liệu đầu vào."""
    return [
        {"event": e["event"], "label": e["label"]["name"],
         "actor": (e.get("actor") or {}).get("login"), "created_at": e["created_at"]}
        for e in events if e.get("event") in ("labeled", "unlabeled")
    ]


def atomic_write(path: Path, text: str) -> None:
    """Ghi file tạm cùng thư mục; chỉ thay file đích khi đã ghi hoàn chỉnh."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.",
            suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def fetch_label_events(gh: GitHub, number: int) -> list[dict]:
    path = RAW / "events" / f"{number}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    evs = extract_label_events(gh.paginate(f"/repos/{REPO}/issues/{number}/events"))
    atomic_write(path, json.dumps(evs, ensure_ascii=False))
    return evs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    if args.n <= 0 or args.workers <= 0:
        ap.error("--n and --workers must be positive")

    (RAW / "events").mkdir(parents=True, exist_ok=True)
    gh = GitHub()
    stats = {}
    issues = fetch_issues(gh, args.n, stats=stats)
    atomic_write(RAW / "issues.jsonl", "".join(
        json.dumps(it, ensure_ascii=False) + "\n" for it in issues
    ))
    created = [it["created_at"] for it in issues]
    meta = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "repo": REPO, "n_issues": len(issues), **stats,
        "oldest_created_at": min(created, default=None),
        "newest_created_at": max(created, default=None),
    }
    atomic_write(RAW / "fetch_meta.json", json.dumps(meta, ensure_ascii=False, indent=2) + "\n")

    print("Fetching label events ...")
    with ThreadPoolExecutor(args.workers) as ex:  # ít worker để tránh secondary rate limit
        for i, _ in enumerate(ex.map(lambda it: fetch_label_events(gh, it["number"]), issues), 1):
            if i % 100 == 0:
                print(f"  events {i}/{len(issues)}")
    print("Done.")


if __name__ == "__main__":
    main()
