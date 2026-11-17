# Task 04 — Đánh giá LLM: chỉnh trên dev, chấm test đúng 1 lần

## Mục tiêu
Script đánh giá công bằng LLM vs baseline TF-IDF trên area (chính) và misfiled (phụ): macro-F1, chi phí, độ trễ.

## Yêu cầu
- `src/eval_llm.py --split dev [--limit N] --prompt prompts/area_vX.md`:
  - Chạy classifier trên dev (có `--limit` + lấy mẫu phân tầng cố định seed để tiết kiệm quota free tier).
  - Ghi `reports/llm_dev_runs/<prompt_version>.json`: macro-F1, per-class, confusion, tỉ lệ needs_human, F1 trên phần model tự tin, latency p50/p95, tổng tokens, số lỗi.
- `--split test`: **khoá 1 lần**. Trước khi chạy kiểm `reports/llm_test_lock.json`; nếu đã tồn tại → từ chối (không có cờ bỏ qua). Lock ghi prompt hash, model, thời điểm, git commit hiện tại. Kết quả ghi `reports/results_llm_test.json` + `reports/llm_test_predictions.csv`.
- `src/compare.py`: đọc baseline + LLM test results → `reports/comparison.md` (bảng macro-F1, accuracy, needs_human %, latency p50/p95, chi phí USD = 0 trên free tier kèm số token để quy đổi nếu trả phí — đơn giá lấy từ config, ghi rõ nguồn/ngày, để trống nếu chưa xác minh).
- `src/error_analysis.py`: lấy các ca sai của LLM và baseline trên test → `reports/error_analysis.md` (bảng: issue link, title, nhãn thật, dự đoán mỗi model, reason của LLM). Không bình luận bịa; phần nhận xét để người review viết.

## Tests PHẢI PASS
- Lock: chạy test lần 2 → raise, không gọi classifier (mock).
- Metrics tính đúng trên fixture nhỏ (so với sklearn).
- Lấy mẫu dev phân tầng cố định seed → cùng kết quả mỗi lần.
```
uv run pytest tests -q
```
## Người review chạy thật
Vòng chỉnh prompt trên dev (mỗi vòng 1 file `prompts/area_vN.md`), rồi chạy test **một lần**.
