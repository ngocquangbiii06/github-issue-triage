# Task 04 — Đánh giá LLM: chỉnh trên dev, chấm test đúng 1 lần

## Bối cảnh
- Bài toán chính: component group (7 nhóm, `src/taxonomy.py`), chỉ issue có `component` ∈ GROUP_NAMES.
- Phụ: misfiled (`form_type_guess` của LLM khác `template_label`) — đánh giá trên **cùng tập issue** của bài toán chính (không gọi thêm API), báo cáo số mẫu dương thật.
- Classifier: `src/llm_classifier.py` (cache theo issue+prompt hash+model, ném `QuotaExhausted` khi hết quota ngày).
- Quota Groq free tier có thể chỉ vài trăm lượt/ngày → mọi lần chạy phải **dừng an toàn và resume được** nhờ cache.

- Hạn mức đo thật (PLAN.md): 1.000 request/ngày, **8.000 token/phút** mỗi model. → `llm_classifier` phải giãn nhịp chủ động: đọc `x-ratelimit-remaining-tokens` / `x-ratelimit-reset-tokens` (dạng "2.332s", "1m26.4s") và ngủ tới khi reset nếu token còn lại < ước tính call tiếp theo; 429 với retry-after ngắn → ngủ rồi thử lại (không tính vào số retry JSON).

## Yêu cầu
1. `src/eval_llm.py --split dev --limit N [--prompt prompts/component_vX.md] [--model ...]`
   - Dev: lấy mẫu phân tầng theo component, seed cố định (cùng N → cùng tập issue).
   - Khi gặp `QuotaExhausted` → ghi kết quả từng phần (đánh dấu `complete: false`, số issue đã xong) rồi thoát mã 2.
   - Ghi `reports/llm_dev_runs/<prompt_version>__<model_slug>__n<N>.json`: macro-F1, accuracy, per-class, confusion, tỉ lệ needs_human, macro-F1 trên phần không needs_human (+ coverage), misfiled P/R/F1 + số dương, latency p50/p95 (chỉ call không cache), tổng prompt/completion tokens, số lỗi, `complete`.
   - Ghi lại header rate limit cuối cùng Groq trả về (`x-ratelimit-limit-requests`, `x-ratelimit-limit-tokens`, `x-ratelimit-remaining-*` nếu có) vào JSON — cần `llm_classifier` trả thêm field này (sửa nhỏ, có test).
2. `--split test`: **khoá 1 cấu hình**.
   - `reports/llm_test_lock.json` tạo lúc bắt đầu: prompt_hash, prompt_version, model, thời điểm, git commit (`git rev-parse HEAD`, lỗi thì null), `complete: false`.
   - Lock đã tồn tại và **cùng** prompt_hash + model + chưa complete → resume (issue đã cache không gọi lại). Lock khác cấu hình hoặc đã complete → từ chối, mã thoát 1. Không có cờ bỏ qua.
   - Chạy hết → `complete: true`, ghi `reports/results_llm_test.json` + `reports/llm_test_predictions.csv` (number, url, title, component, llm_component, confidence, needs_human, form_type_guess, template_label, target, misfiled, llm_misfiled, reason).
3. `src/compare.py` → `reports/comparison.md`: bảng baseline majority / TF-IDF / LLM trên **cùng tập test**: macro-F1, accuracy, needs_human %, macro-F1 phần tự tin + coverage, latency p50/p95, tokens, chi phí USD.
   - Chi phí free tier = 0 thực trả. Thêm cột "chi phí ước tính nếu trả phí" = tokens × đơn giá trong `src/config.py` (`PRICE_PER_1M = {"openai/gpt-oss-20b": {"input": 0.075, "output": 0.30}, ...}` kèm comment nguồn: trang models Groq đọc 2026-11-17). Model không có giá → "chưa có giá".
   - Misfiled: bảng TF-IDF baseline (từ `reports/results_misfiled_baseline.json`, ghi rõ tập đánh giá khác nếu khác) vs LLM, kèm số mẫu dương.
4. `src/error_analysis.py` → `reports/error_analysis.md`: confusion matrix LLM và TF-IDF; bảng các ca LLM sai (link, title, nhãn thật, LLM, TF-IDF, confidence, reason); bảng ca cả hai cùng sai. Không tự viết nhận xét — để mục "Nhận xét (người review viết)" trống.
5. Thêm 3–5 câu hỏi phỏng vấn vào `LEARN.md` (dev/test discipline, lock, needs_human trade-off coverage vs F1, chi phí/latency).

## Tests PHẢI PASS
- Lock: cấu hình khác → raise, không gọi classifier; cùng cấu hình chưa complete → resume không gọi lại issue đã cache; complete → raise.
- QuotaExhausted giữa chừng → file kết quả `complete: false`, mã thoát 2.
- Metrics khớp sklearn trên fixture; latency chỉ tính call không cache.
- Lấy mẫu dev phân tầng: cùng seed+N → cùng danh sách; không lấy issue test.
```
uv run pytest tests -q -p no:cacheprovider
```
## Người review chạy thật
Vòng chỉnh prompt trên dev (mỗi vòng 1 file `prompts/component_vN.md`), chọn cấu hình, rồi chạy test **một cấu hình duy nhất** (có thể resume qua nhiều ngày vì quota).
