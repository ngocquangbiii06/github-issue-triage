# Task 01 — Lấy thêm issue (~3.000) + metadata, resume được

## Mục tiêu
Mở rộng `src/fetch_issues.py` để lấy ~3.000 issue **đã đóng** mới nhất của `streamlit/streamlit` (không lấy PR), kèm events gắn nhãn, chạy lại không gọi API thừa. Thêm báo cáo đếm nhãn `area:*` để chủ project chốt bài toán.

## Hiện trạng
- `src/github_client.py`: `GitHub.get()` (retry, rate limit), `GitHub.paginate()` (Link header). Giữ nguyên API, chỉ sửa nếu cần.
- `src/fetch_issues.py`: lấy N issue, events cache ở `data/raw/events/<number>.json`. Đã có 1.000 issue trong `data/raw/issues.jsonl`.

## Yêu cầu
1. `src/fetch_issues.py --n 3000`:
   - Vẫn dùng `/repos/streamlit/streamlit/issues?state=closed&sort=created&direction=desc`, bỏ item có key `pull_request`.
   - Ghi `data/raw/issues.jsonl` (ghi file tạm rồi rename để không hỏng file khi bị ngắt).
   - Events: giữ cache theo file; issue đã có file events thì không gọi lại.
   - Ghi `data/raw/fetch_meta.json`: `fetched_at` (UTC ISO), `repo`, `n_issues`, `n_prs_skipped`, `pages_fetched`, `oldest_created_at`, `newest_created_at`.
   - Không in token.
2. Tách hàm thuần (không I/O mạng) để test được: lọc PR, `slim()`, trích events labeled/unlabeled.
3. `src/label_report.py`: đọc `data/raw/issues.jsonl` + events, in ra (và ghi `reports/label_counts.md`):
   - Tổng issue, khoảng thời gian.
   - Bảng mỗi nhãn `area:*`: số issue có nhãn đó, số issue trong 80% cũ nhất / 20% mới nhất (theo `created_at`).
   - Số issue có ≥1 nhãn area, số issue có ≥2 nhãn area.
   - Ai gắn nhãn area: đếm theo nhóm `author` (actor == người tạo issue) / `bot` (login chứa "bot") / `other` (maintainer).
   - Bảng tương tự (rút gọn, top 15) cho `feature:*` để so sánh độ phủ.
4. Tests trong `tests/test_fetch.py` (mock `requests`/`GitHub.get`, không mạng):
   - Lọc PR đúng; dừng đúng khi đủ N.
   - `paginate` theo `Link: rel=next` qua ≥2 trang.
   - Rate limit: response 403 với `X-RateLimit-Remaining: 0` → gọi `time.sleep` rồi retry (mock sleep); 429 + `Retry-After` → sleep đúng số giây + 1.
   - Events: chỉ giữ labeled/unlabeled; có cache thì không gọi API.
   - `label_report` đếm đúng trên fixture nhỏ (tạo trong `tests/fixtures/` hoặc `tmp_path`).

## Lệnh test PHẢI PASS
```
uv run pytest tests/test_fetch.py -q
uv run python -c "import ast,sys; [ast.parse(open(f,encoding='utf-8').read()) for f in ['src/fetch_issues.py','src/label_report.py']]"
```

## Người review sẽ chạy thật (Codex không chạy)
```
uv run python src/fetch_issues.py --n 3000
uv run python src/label_report.py
```
