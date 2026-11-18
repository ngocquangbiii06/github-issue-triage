"""Sinh n8n/workflows/shadow_mode_noauth.json từ shadow_mode.json.

Dùng khi chưa có GitHub token: GitHub API không xác thực chỉ cho 60 request/giờ/IP,
nên bản này bỏ credential và giảm số issue cập nhật ground truth mỗi ngày xuống 20
(~20 lần đọc issue + ~20 lần đọc events). Mọi request tới GitHub vẫn chỉ là GET.

Chạy: uv run python scripts/make_noauth_workflow.py
"""
import json
from pathlib import Path

SRC = Path("n8n/workflows/shadow_mode.json")
DST = Path("n8n/workflows/shadow_mode_noauth.json")
PENDING_LIMIT = 20


def main():
    wf = json.loads(SRC.read_text(encoding="utf-8"))
    wf["name"] = wf["name"] + " (no GitHub token)"
    wf.pop("id", None)
    wf["active"] = False
    for node in wf["nodes"]:
        params = node.get("parameters", {})
        if node.pop("credentials", None) is not None:
            params["authentication"] = "none"
            params.pop("genericAuthType", None)
        url = params.get("url")
        if isinstance(url, str) and "pending_ground_truth?limit=" in url:
            params["url"] = url.replace("limit=50", f"limit={PENDING_LIMIT}")
    DST.write_text(json.dumps(wf, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {DST}")


if __name__ == "__main__":
    main()
