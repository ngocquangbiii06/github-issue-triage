# Task 07 — Kết hợp TF-IDF + LLM, needs_human theo bất đồng

## Bối cảnh (số đã đo trên dev, PLAN.md)
- TF-IDF component: dev CV macro-F1 0,798; test 0,771.
- LLM `component_v1` trên 70 issue dev: macro-F1 0,665; confidence gần như luôn 0,8–1,0 → `needs_human` theo confidence = 0%. Cần tín hiệu khác để đẩy sang người duyệt.

## Làm
1. `src/eval_llm.py`: mỗi lần chạy dev ghi thêm CSV dự đoán từng issue cạnh file JSON: `reports/llm_dev_runs/<cùng tên>.csv` (number, component, llm_component, confidence, needs_human, form_type_guess, template_label, target, misfiled, llm_misfiled, status). Thêm cờ `--seed` (mặc định giữ seed hiện tại) cho dev để lấy mẫu dev khác kiểm tra overfit prompt; tên file chứa seed khi seed khác mặc định. Không thay đổi hành vi test/lock.
2. `src/baseline_component.py`: ghi thêm `reports/component_baseline_dev_oof.csv` = xác suất out-of-fold trên dev (`cross_val_predict(method="predict_proba")`, cùng C đã chọn, cùng 5-fold seed 42): number, component, pred, proba từng lớp. Không đổi số trong `results_component_baseline.json`.
3. `src/ensemble.py`:
   - Input dev: CSV LLM dev (tham số `--llm-dev <csv>`) join với OOF TF-IDF theo number.
   - Chính sách: `tfidf_only`, `llm_only`, `agree_or_human` (cùng nhãn → tự động; khác → needs_human), `tfidf_threshold` (proba TF-IDF ≥ t → TF-IDF, ngược lại → LLM), `tfidf_threshold_or_human` (≥ t → TF-IDF, ngược lại → needs_human). t chọn trên dev (lưới 0.30–0.95 bước 0.05), tiêu chí: macro-F1 phần tự động với ràng buộc coverage ≥ 0.7 (tham số).
   - Báo cáo mỗi chính sách: coverage, macro-F1 & accuracy phần tự động, macro-F1 toàn tập khi coi needs_human = sai (để không gian lận), n.
   - Test: chỉ chạy khi có `reports/llm_test_predictions.csv`; dùng TF-IDF test từ `reports/component_baseline_test_predictions.csv` (cần thêm proba từng lớp vào file này ở mục 2 — thêm cột, không đổi cột cũ) và **t đã chọn trên dev** (đọc từ kết quả dev, không chọn lại).
   - Ghi `reports/results_ensemble.json` (dev + test nếu có), in bảng markdown.
4. Câu hỏi phỏng vấn (3–5) → `tasks/learn/07.md`.

## KHÔNG đụng
`src/llm_classifier.py`, `src/config.py`, `prompts/`, `reports/llm_dev_runs/*.json` hiện có, `reports/llm_test_lock.json`, `LEARN.md`, `PLAN.md`, `pyproject.toml`, `uv.lock`. Người review đang chạy eval dev thật song song — không xoá/sửa file trong `reports/llm_dev_runs/` và `data/cache/`.

## Tests PHẢI PASS
- OOF: không có issue nào được dự đoán bởi model đã thấy nó (kiểm bằng fixture nhỏ).
- Chọn t chỉ dùng dev (hàm chọn ngưỡng không nhận test).
- Metric needs_human-as-wrong đúng trên fixture.
- eval_llm `--seed` khác → mẫu khác, cùng seed → cùng mẫu; CSV dev được ghi.
```
uv run pytest tests -q -p no:cacheprovider
```
