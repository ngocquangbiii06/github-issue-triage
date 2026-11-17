# Task 05 — Shadow mode: n8n + Postgres + predictor, docker-compose

## Mục tiêu
Chạy nền: định kỳ lấy issue MỚI của streamlit/streamlit (chỉ đọc), dự đoán area + misfiled, lưu DB để sau này so với nhãn maintainer gắn. **Không gửi bất cứ gì lên GitHub.**

## Yêu cầu
- `src/predictor_api.py` (FastAPI): `POST /predict` nhận `{number,title,body}` → gọi `llm_classifier` (+ baseline TF-IDF đã lưu bằng joblib) → trả cả hai dự đoán. `GET /health`.
- `db/init.sql`: bảng `predictions` (issue_number, created_at, fetched_at, model, prompt_version, area_pred, misfiled_pred, confidence, needs_human, latency_ms, raw_json) và `ground_truth` (issue_number, labels, checked_at). Khoá chính tránh trùng.
- `n8n/workflows/shadow_mode.json` (import được):
  1. Schedule (mỗi 30 phút).
  2. HTTP GET `/repos/streamlit/streamlit/issues?state=all&since=<last_run>` dùng GitHub token **read-only** từ credential n8n (không hardcode); bỏ PR.
  3. Bỏ issue đã có trong DB → POST predictor → INSERT Postgres.
  4. Nhánh 2 (mỗi ngày): cập nhật `ground_truth` từ nhãn hiện tại của các issue đã dự đoán.
  - Workflow **không có** node nào gọi method POST/PATCH/PUT/DELETE tới api.github.com.
- `docker-compose.yml`: services `postgres`, `n8n`, `predictor`; volumes; đọc secret từ `.env`; không có secret trong file.
- `src/shadow_report.py`: đọc DB → số issue đã dự đoán, khoảng thời gian, agreement với ground_truth (khi đã có nhãn) → `reports/shadow_mode.md`.

## Tests PHẢI PASS
- `tests/test_predictor_api.py` (TestClient, mock classifier).
- `tests/test_workflow_readonly.py`: parse `shadow_mode.json`, assert không node HTTP nào tới `api.github.com` dùng method khác GET.
- `docker compose config` hợp lệ (người review chạy, cần Docker).
```
uv run pytest tests -q
```
