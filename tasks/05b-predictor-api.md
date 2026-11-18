# Task 05b — Predictor API + shadow report (song song với task 04)

Đọc `tasks/05-shadow-mode.md` (mục 2 và 6), `scripts/run_local_shadow.md` (payload mà workflow n8n gửi — khớp đúng), `src/shadow_store.py` (đã có, dùng lại hàm của nó).

## Làm
1. `src/predictor_api.py` (FastAPI `app`):
   - `GET /health` → `{status, model, prompt_version, tfidf_loaded, db}`.
   - `POST /shadow/run` theo spec 05 mục 2: bỏ PR; bỏ issue đã có prediction `ok` (cùng model+prompt_version); `template_label` lấy từ nhãn type hiện tại của issue (ghi chú: issue mới chỉ có nhãn form); `text_component` bằng `build_dataset.component_text`; TF-IDF từ `models/tfidf_component.joblib` (thiếu file → bỏ qua TF-IDF, ghi null, không crash); LLM bằng `llm_classifier.LLMClassifier` (khởi tạo lười; thiếu key → status `error` rõ ràng, không crash). Tối đa `max_predict` (mặc định 20). `QuotaExhausted` → phần còn lại `skipped_quota`. Ghi `runs`. Trả tóm tắt JSON.
   - `GET /shadow/pending_ground_truth?limit=50`, `POST /shadow/ground_truth` (dùng quy tắc lọc bot giống `build_dataset`: `last_label_actors`, `actor_is_bot`, `group_of`), `GET /shadow/stats`.
   - DB từ `DATABASE_URL` qua `shadow_store`; `init_db()` lúc startup.
2. `src/shadow_report.py` → `reports/shadow_mode.md` từ `shadow_store.stats()` + bảng runs gần nhất. Không có dữ liệu → "chưa có". Dòng đầu có dạng `Shadow mode: N issue đã dự đoán` để README đọc.
3. Câu hỏi phỏng vấn → `tasks/learn/05b.md`.

## KHÔNG đụng
`src/llm_classifier.py`, `src/config.py`, `src/eval_llm.py`, `src/compare.py`, `src/error_analysis.py`, `tests/test_llm_classifier.py`, `tests/test_eval*.py`, `LEARN.md`, `PLAN.md`, `pyproject.toml`, `uv.lock`, `.gitignore` (agent khác làm task 04 song song). Nếu thấy cần sửa shadow_store thì được sửa, giữ test cũ pass.

## Tests PHẢI PASS
`tests/test_shadow_api.py` (TestClient, SQLite tmp, mock LLMClassifier + TF-IDF): dedupe; max_predict; QuotaExhausted → skipped_quota rồi lần sau dự đoán tiếp; bỏ PR; thiếu model TF-IDF không crash; ground_truth bỏ nhãn bot; stats đúng. Cộng toàn bộ suite.
```
uv run pytest tests -q -p no:cacheprovider
```
