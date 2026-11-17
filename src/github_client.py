"""GitHub REST client nhỏ: phân trang theo Link header + xử lý rate limit + retry."""
from __future__ import annotations

import os
import subprocess
import time

import requests
from dotenv import load_dotenv

API = "https://api.github.com"


def get_token() -> str:
    load_dotenv()
    token = os.getenv("GITHUB_TOKEN")
    if token:
        return token
    # fallback: token của gh CLI (không in ra, không lưu xuống đĩa)
    return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()


class GitHub:
    def __init__(self, token: str | None = None, max_retries: int = 5):
        self.s = requests.Session()
        self.s.headers.update({
            "Authorization": f"Bearer {token or get_token()}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "issue-triage-research",
        })
        self.max_retries = max_retries

    def _wait_for_rate_limit(self, r: requests.Response) -> float | None:
        """Trả về số giây cần chờ nếu bị rate limit, None nếu không."""
        if r.status_code not in (403, 429):
            return None
        if "Retry-After" in r.headers:  # secondary rate limit
            return float(r.headers["Retry-After"]) + 1
        if r.headers.get("X-RateLimit-Remaining") == "0":  # primary rate limit
            return max(0.0, int(r.headers["X-RateLimit-Reset"]) - time.time()) + 2
        return None

    def get(self, url: str, params: dict | None = None) -> requests.Response:
        if not url.startswith("http"):
            url = API + url
        for attempt in range(self.max_retries):
            try:
                r = self.s.get(url, params=params, timeout=30)
            except requests.RequestException as e:
                wait = 2 ** attempt
                print(f"  network error {e!r}, retry in {wait}s")
                time.sleep(wait)
                continue
            wait = self._wait_for_rate_limit(r)
            if wait is not None:
                print(f"  rate limited, sleeping {wait:.0f}s")
                time.sleep(wait)
                continue
            if r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            # chủ động chậm lại khi gần hết quota
            if int(r.headers.get("X-RateLimit-Remaining", "1000")) < 50:
                time.sleep(2)
            return r
        raise RuntimeError(f"GET {url} failed after {self.max_retries} retries")

    def paginate(self, url: str, params: dict | None = None):
        """Duyệt từng item qua mọi trang (theo Link: rel=next)."""
        params = dict(params or {})
        params.setdefault("per_page", 100)
        while url:
            r = self.get(url, params=params)
            yield from r.json()
            url = r.links.get("next", {}).get("url")
            params = None  # URL 'next' đã chứa sẵn query
