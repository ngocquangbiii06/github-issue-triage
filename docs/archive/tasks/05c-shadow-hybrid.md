# Task 05c — Shadow mode dùng chính sách lai TF-IDF → LLM

## Bối cảnh
- Dev (PLAN.md, `reports/results_ensemble.json`): chính sách `tfidf_threshold` (TF-IDF proba ≥ t → dùng TF-IDF; ngược lại → LLM) tốt nhất trên dev, t chọn trên dev.
- Quota Groq có giới hạn token/ngày; một lần chấm test đang chạy nền và cần quota. Shadow mode không được tiêu quota vô ích.
- **Một tiến trình eval test đang chạy và tự resume mỗi 30 phút; nó import `src/config.py`, `src/llm_classifier.py`, `src/taxonomy.py`, `prompts/component_v2.md`. TUYỆT ĐỐI không sửa các file đó** (đổi chúng có thể làm đổi prompt hash / cấu hình giữa chừng).

## Làm
1. `src/shadow_config.py` (file mới): `SHADOW_LLM_POLICY` ∈ {`hybrid`, `llm_all`, `off`} (mặc định `hybrid`, ghi đè bằng env `SHADOW_LLM_POLICY`); `SHADOW_TFIDF_THRESHOLD` đọc từ `reports/results_ensemble.json` (ngưỡng đã chọn trên dev của `tfidf_threshold`), fallback 0.5 kèm cảnh báo; `SHADOW_PROMPT_PATH` = `prompts/component_v2.md` (env ghi đè được); `SHADOW_MAX_PREDICT` mặc định 20.
2. `src/predictor_api.py` + `src/shadow_store.py`:
   - Mỗi issue: luôn chạy TF-IDF. `hybrid`: proba ≥ t → `route="tfidf"`, không gọi LLM; ngược lại gọi LLM → `route="llm"`. `llm_all`: luôn gọi LLM. `off`: không bao giờ gọi LLM (`route="tfidf"`).
   - `final_component` = component theo route. Cột mới trong `predictions`: `route`, `final_component`, `tfidf_threshold`, `policy`. `init_db()` tự thêm cột còn thiếu cho DB SQLite/Postgres cũ (ALTER TABLE ADD COLUMN an toàn) hoặc ghi rõ cần xoá DB local.
   - QuotaExhausted khi route=llm → lưu dự đoán TF-IDF với `status="ok"`, `route="tfidf_quota_fallback"` (không bỏ issue), ghi nhận trong runs.
   - `/health` trả policy + threshold. `/shadow/stats` thêm phân bố route và agreement theo `final_component`.
   - Misfiled: chỉ có khi LLM được gọi; nếu không → null.
3. `src/shadow_report.py`: thêm phân bố route, agreement theo final_component (kèm n).
4. Cập nhật `scripts/run_local_shadow.md` (biến env mới).
5. Câu hỏi phỏng vấn (3) → `tasks/learn/05c.md`.

## KHÔNG đụng
`src/config.py`, `src/llm_classifier.py`, `src/taxonomy.py`, `prompts/`, `src/eval_llm.py`, `reports/` (trừ đọc), `data/`, `LEARN.md`, `PLAN.md`, `pyproject.toml`, `uv.lock`. Không gọi mạng.

## Tests PHẢI PASS
`tests/test_shadow_api.py` (mở rộng): hybrid gọi LLM chỉ khi proba < t; off không gọi LLM; QuotaExhausted → tfidf_quota_fallback; threshold đọc từ JSON fixture; DB cũ thiếu cột vẫn chạy. Cộng toàn suite.
```
uv run pytest tests -q -p no:cacheprovider
```
