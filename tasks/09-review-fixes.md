# Task 09 — Sửa các phát hiện từ code review (logs/codex-review-r1.log)

## RÀNG BUỘC CỨNG
Một lần chấm test LLM đang chạy nền và tự resume. **Không sửa**: `src/config.py`, `src/llm_classifier.py`, `src/taxonomy.py`, `src/eval_llm.py`, `prompts/`, `reports/llm_test_lock.json`, `reports/results_llm_test.json`, `reports/llm_test_predictions.csv`, `reports/frozen_test_config.json`, `data/`, `models/`. **Không đọc nội dung** `reports/results_llm_test.json` / `reports/llm_test_predictions.csv` (chưa xong, không được nhìn kết quả giữa chừng). Không mạng. Không `uv add`. Không commit.

## Sửa
1. **Ensemble khoá ngưỡng (#1, #7)** — `src/ensemble.py`:
   - Chế độ test đọc chính sách + ngưỡng từ `reports/frozen_test_config.json` (`ensemble.primary_policy`, `ensemble.threshold`, `secondary_policies`) — KHÔNG chọn lại ngưỡng khi có test. Dev vẫn chọn như cũ.
   - Thống nhất `needs_human`: dự đoán LLM có `needs_human=True` → coi là chuyển người duyệt trong mọi chính sách có dùng LLM; báo thêm cột "raw" (bỏ qua needs_human) để so sánh.
2. **Phân tích độ nhạy nhãn (#3)** — `src/compare.py`: thêm bảng chấm lại mọi model trên tập con test chỉ gồm issue mà mọi nhãn `feature:*` hiện tại đều có event `labeled` cuối do actor không phải bot (bỏ nhãn "chưa rõ nguồn"). Tính từ `data/raw` + CSV dự đoán (dùng hàm có sẵn trong `build_dataset.py`: `last_label_actors`, `actor_is_bot`, `read_snapshot`). Thiếu `data/raw` → ghi "chưa đo".
3. **Khớp nguồn (#9)** — `src/compare.py`, `src/error_analysis.py`: tính lại macro-F1/accuracy từ CSV dự đoán và so với JSON; lệch > 1e-9 → lỗi. Ghi sha256 của mọi file nguồn vào đầu report. Kiểm tra `reports/frozen_test_config.json`: sha256 của `data/processed/issues.parquet`, `models/tfidf_component.joblib`, `prompts/component_v2.md` và prompt hash/model trong lock phải khớp → nếu không, lỗi rõ ràng.
4. **README / hình (#17)** — `src/make_figures.py`, `src/make_readme_tables.py`: chỉ vẽ/nhúng hình và số LLM test khi `complete is True`; JSON hỏng → báo lỗi thay vì `{}`; hình LLM tồn tại nhưng report chưa complete → không nhúng (và xoá hình cũ khi chạy make_figures).
5. **Shadow (#8, #10, #11, #14, #16)**:
   - `src/shadow_store.py` + `src/predictor_api.py`: thêm cột `config_hash` = sha256(prompt file content + model + policy + threshold + sha256 model TF-IDF); `has_ok_prediction` so cả config_hash (cấu hình đổi → dự đoán lại, ghi đè). `stats()` tách `n_ground_truth_checked` và `n_scorable_component` / `n_scorable_misfiled`.
   - Misfiled: lúc dự đoán, form gốc = `detect_form(body)` (heading form), fallback nhãn type hiện tại; ground truth dùng `initial_type` nhưng **chỉ tính event của actor không phải bot** (viết hàm mới trong predictor/shadow, không sửa build_dataset). Không xác định được → null.
   - `max_predict` giới hạn phía server ≤ `SHADOW_MAX_PREDICT_CAP` (mặc định 50, trong `src/shadow_config.py`). Nếu env `PREDICTOR_TOKEN` được đặt → các endpoint POST yêu cầu header `X-Predictor-Token` khớp (so sánh hằng thời gian); không đặt → giữ hành vi cũ (local). Cập nhật cả hai workflow n8n gửi header `X-Predictor-Token: {{$env.PREDICTOR_TOKEN}}` khi gọi predictor; compose truyền `PREDICTOR_TOKEN` (tuỳ chọn, `${PREDICTOR_TOKEN:-}`) cho cả n8n và predictor; `.env.example` thêm dòng trống.
   - Workflow n8n: các node GET GitHub bật `continueOnFail`/`onError: continueRegularOutput` để 1 issue 404 không chặn vòng lặp; trang issue mới `per_page=100`. Sửa `scripts/make_noauth_workflow.py` nếu cần để bản no-auth sinh ra vẫn đúng, rồi chạy lại nó.
   - `src/shadow_report.py --stdout` in report ra stdout (để chạy trong container: `docker compose exec predictor python src/shadow_report.py --stdout > reports/shadow_mode.md`). Cập nhật `scripts/run_local_shadow.md` + đoạn Reproduce trong README tương ứng.
6. **README — mục Limitations** (chỉ thêm bullet, ngắn, tiếng Anh): test cohort từng được dùng để đếm số mẫu mỗi lớp khi chọn bài toán (#2) → shadow mode là phép đo tương lai; nhãn lấy tại thời điểm fetch, không dựng lại tại cutoff (#4); cache events không làm mới khi fetch lại (#5); C của TF-IDF chọn trên toàn dev nên OOF hơi lạc quan, ngưỡng ensemble chọn trên dev đã dùng để viết prompt v2 (#6); prompt injection chỉ được giảm nhẹ bằng chỉ dẫn + chính sách TF-IDF trước (#12); n8n đọc trang mới nhất, có thể bỏ sót issue khi downtime dài (#15); Postgres 16 chỉ được n8n hỗ trợ tương thích.
7. Câu hỏi phỏng vấn (3–5) → `tasks/learn/09.md` (code review, khoá cấu hình, sensitivity analysis).

## Tests PHẢI PASS
Thêm test cho: ensemble đọc ngưỡng frozen ở chế độ test; needs_human trong ensemble; sensitivity subset trên fixture; compare phát hiện CSV lệch JSON; config_hash đổi → dự đoán lại; PREDICTOR_TOKEN bắt buộc khi đặt; max_predict cap; misfiled bỏ event bot; workflow có continueOnFail và vẫn chỉ GET; make_readme_tables không nhúng hình LLM khi incomplete.
```
uv run pytest tests -q -p no:cacheprovider
```
