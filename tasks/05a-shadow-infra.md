# Task 05a — Hạ tầng shadow mode (chạy SONG SONG với task 02)

Đọc `tasks/05-shadow-mode.md` để hiểu bức tranh. Task này chỉ làm phần **không phụ thuộc** task 02. Phần predictor API (mục 2) và `shadow_report.py` (mục 6) để task 05b.

## Làm
- Mục 1: `src/shadow_store.py` (SQLAlchemy Core; `DATABASE_URL`, mặc định `sqlite:///data/shadow.db`): tạo bảng `predictions`, `ground_truth`, `runs` đúng cột trong spec 05; hàm `init_db()`, `upsert_prediction()`, `has_ok_prediction(number, model, prompt_version)`, `start_run()/finish_run()`, `upsert_ground_truth()`, `pending_ground_truth(limit)`, `stats()`. Chạy được trên cả SQLite và Postgres (không dùng cú pháp riêng một DB; upsert viết theo kiểu select-then-insert/update trong transaction).
- Mục 3: `n8n/workflows/shadow_mode.json` theo spec 05 (gọi các endpoint `/shadow/run`, `/shadow/pending_ground_truth`, `/shadow/ground_truth` của predictor — predictor sẽ làm ở 05b). GitHub chỉ GET.
- Mục 4: `docker-compose.yml` + `Dockerfile` (predictor chạy `uvicorn predictor_api:app --app-dir src --host 0.0.0.0 --port 8000`; file `src/predictor_api.py` chưa tồn tại cũng được — chỉ cần compose hợp lệ). Postgres có healthcheck; n8n dùng Postgres; volumes `pg_data/`, `n8n_data/`. Cập nhật `.env.example` thêm `POSTGRES_PASSWORD=`, `N8N_ENCRYPTION_KEY=`, `DATABASE_URL=` (trống, kèm comment).
- Mục 5: `scripts/run_local_shadow.md` (local: SQLite + uvicorn + `npx n8n`; docker: `docker compose up -d`).

## KHÔNG đụng
`src/build_dataset.py`, `src/config.py`, `src/llm_classifier.py`, `src/taxonomy.py`, `prompts/`, `tests/test_llm_classifier.py`, `tests/test_dataset.py`, `LEARN.md`, `.gitignore`, `pyproject.toml`, `uv.lock` (deps đã cài sẵn: sqlalchemy, fastapi, uvicorn, pyyaml, psycopg, httpx). Một agent khác đang sửa các file đó cùng lúc.
Câu hỏi phỏng vấn (3–5 câu, tiếng Việt) ghi vào `tasks/learn/05a.md` thay vì LEARN.md.

## Tests PHẢI PASS
- `tests/test_shadow_store.py`: SQLite tmp; upsert idempotent; has_ok_prediction; pending_ground_truth; stats; runs.
- `tests/test_workflow_readonly.py` và `tests/test_compose.py` như spec 05.
```
uv run pytest tests/test_shadow_store.py tests/test_workflow_readonly.py tests/test_compose.py -q -p no:cacheprovider
```
