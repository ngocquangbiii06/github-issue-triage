# Task 05 — Shadow mode: n8n + predictor + DB, docker-compose

## Mục tiêu
Chạy nền: định kỳ lấy issue MỚI của streamlit/streamlit (chỉ đọc), dự đoán component group + misfiled, lưu DB để sau này so với nhãn do **người** gắn (giống quy tắc trong `src/build_dataset.py`). **Không gửi bất cứ gì lên GitHub.**

Máy dev hiện **chưa có Docker** → phải chạy được 2 chế độ:
- Local: predictor bằng `uv run`, DB SQLite (`data/shadow.db`, gitignore), n8n bằng `npx n8n`.
- Docker: `docker-compose.yml` với `postgres`, `n8n`, `predictor`.
Khác biệt chỉ nằm ở biến `DATABASE_URL`.

## Yêu cầu
1. `src/shadow_store.py`: SQLAlchemy Core, `DATABASE_URL` (mặc định `sqlite:///data/shadow.db`). Bảng:
   - `predictions` (PK issue_number+model+prompt_version): created_at, fetched_at, title, url, form_label (template_label), component_pred, form_type_guess, misfiled_pred, confidence, needs_human, tfidf_component, tfidf_proba, latency_ms, prompt_tokens, completion_tokens, status (`ok`/`error`/`skipped_quota`), raw_json.
   - `ground_truth` (PK issue_number): human_feature_labels, component, type_label, template_label, misfiled, state, checked_at.
   - `runs`: run_id, started_at, finished_at, n_seen, n_new, n_predicted, n_skipped_quota, error.
2. `src/predictor_api.py` (FastAPI):
   - `GET /health`.
   - `POST /shadow/run` body `{issues: [GitHub issue JSON...], max_predict: int}`: bỏ PR, bỏ issue đã có prediction ok, tính `template_label` từ nhãn hiện tại (type:bug/enhancement khi issue mới tạo — ghi chú hạn chế), `text_component` bằng hàm của `build_dataset`, chạy TF-IDF (`models/tfidf_component.joblib`) + LLM cho tối đa `max_predict` issue (mặc định 20). `QuotaExhausted` → các issue còn lại `skipped_quota`, lần sau làm tiếp. Ghi `runs`. Trả tóm tắt.
   - `POST /shadow/ground_truth` body `{issues: [...], events: {number: [...]}}`: cập nhật `ground_truth` (chỉ nhãn người gắn).
   - `GET /shadow/stats`: số dự đoán, khoảng thời gian, số có ground truth, agreement.
   - Không có endpoint nào ghi lên GitHub; predictor không cần GitHub token.
3. `n8n/workflows/shadow_mode.json` (import được vào n8n):
   - Nhánh A: Schedule mỗi 30 phút → HTTP GET `https://api.github.com/repos/streamlit/streamlit/issues?state=all&sort=created&direction=desc&per_page=50` (credential header token **read-only** của n8n, không hardcode) → POST `{{PREDICTOR_URL}}/shadow/run`.
   - Nhánh B: Schedule mỗi ngày → GET `{{PREDICTOR_URL}}/shadow/stats` lấy danh sách issue chưa có ground truth hoặc đã cũ (thêm endpoint `GET /shadow/pending_ground_truth?limit=50`) → với mỗi issue GET issue + events (GET) → POST `/shadow/ground_truth`.
   - `PREDICTOR_URL` lấy từ env n8n (`$env.PREDICTOR_URL`), mặc định `http://localhost:8000` (local) / `http://predictor:8000` (compose).
4. `docker-compose.yml`: `postgres:16`, `n8nio/n8n` (dùng postgres làm DB của n8n), `predictor` (Dockerfile mới, `uv sync --frozen`, mount `models/` read-only). Secret lấy từ `.env` (`GROQ_API_KEY`, `POSTGRES_PASSWORD`, `N8N_ENCRYPTION_KEY`); cập nhật `.env.example` (giá trị trống). Volume `pg_data/`, `n8n_data/`.
5. `scripts/run_local_shadow.md`: hướng dẫn chạy local (uvicorn + `npx n8n` + import workflow + tạo credential GitHub read-only token).
6. `src/shadow_report.py` → `reports/shadow_mode.md`: số issue đã dự đoán, khoảng thời gian, số lượt chạy, số skipped_quota, số đã có ground truth, agreement component/misfiled trên phần đã có ground truth (kèm n). Không có dữ liệu → ghi "chưa có".
7. Thêm 3–5 câu hỏi phỏng vấn vào `LEARN.md` (shadow mode là gì, vì sao read-only, idempotent/dedupe, quota).

## Tests PHẢI PASS
- `tests/test_shadow_api.py` (TestClient + SQLite tmp + mock classifier/TF-IDF): dedupe; max_predict; QuotaExhausted → skipped_quota rồi lần sau dự đoán tiếp; bỏ PR; ground_truth bỏ nhãn bot.
- `tests/test_workflow_readonly.py`: parse JSON workflow; mọi node HTTP tới `api.github.com` đều method GET; không có node GitHub nào ngoài HTTP GET; không chứa chuỗi giống token (`ghp_`, `gho_`, `github_pat_`, `gsk_`).
- `tests/test_compose.py`: parse `docker-compose.yml` (PyYAML), không có giá trị secret literal, có 3 service.
```
uv run pytest tests -q -p no:cacheprovider
```
## Người review chạy thật
Local: uvicorn + gọi `/shadow/run` với issue thật lấy bằng `gh api`; sau đó `npx n8n` import workflow. Docker: `docker compose config` (khi có Docker).
