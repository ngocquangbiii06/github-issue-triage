# Task 02 — Dataset area + baseline TF-IDF + baseline phát hiện misfiled

> Chỉ giao sau khi chủ project chốt K area từ `reports/label_counts.md`. Điền vào đây trước khi giao:
> **AREAS = [ ... ]** (5–7 nhãn), còn lại → `other`. **Cách xử lý issue nhiều area: [ ... ]**

## Mục tiêu
1. Bài toán chính: dự đoán area của issue (một trong AREAS hoặc `other`) chỉ từ title + body.
2. Bài toán phụ: phát hiện issue gửi nhầm form (form = bug nhưng nhãn cuối = enhancement, hoặc ngược lại).

## Yêu cầu
- Sửa `src/build_dataset.py` (giữ các cột cũ) để thêm: `areas` (list nhãn area cuối cùng), `area_target` (theo AREAS/other, None nếu không có nhãn area), `misfiled` (bool: `template_label` khác `target`, chỉ tính khi cả hai có).
- Chia dev/test theo thời gian như cũ (80% cũ → dev, 20% mới → test), trên toàn bộ issue đã lấy. Lưu `data/processed/issues.parquet`.
- Text đầu vào cho area: `text_clean` mở rộng — title + toàn bộ nội dung các mục (bỏ heading template, bỏ checklist, bỏ `_No response_`, bỏ mục "Debug info"), cắt 3.000 ký tự. Lý do: area cần chi tiết kỹ thuật, không chỉ Summary.
- `src/baseline_area.py`: TF-IDF + LogisticRegression (class_weight balanced), chọn C bằng 5-fold CV trên dev, fit dev, chấm test. Ghi `reports/results_area_baseline.json` (dev CV macro-F1, test macro-F1, per-class P/R/F1, confusion matrix, số mẫu mỗi lớp, latency) và `reports/area_baseline_test_predictions.csv`. Thêm baseline "majority".
- `src/baseline_misfiled.py`: dùng xác suất của model type (TF-IDF trên text clean, như `src/baseline.py`) — đánh dấu misfiled khi model tự tin trái với nhãn form (ngưỡng chọn trên dev). Báo precision/recall trên test kèm **số mẫu thật** (rất ít — ghi rõ). Ghi `reports/results_misfiled_baseline.json`.
- Không đổi `reports/results_baseline.json` (kết quả type cũ).

## Tests (`tests/test_dataset.py`) PHẢI PASS
- Mapping area → AREAS/other đúng; issue không có area → None.
- Mọi issue test có `created_at` > mọi issue dev.
- Text clean không chứa `### Steps To Reproduce`, `### Why?`, `### Checklist`, `I have searched the`.
- `misfiled` đúng trên fixture.
```
uv run pytest tests -q
```
## Người review chạy thật
```
uv run python src/build_dataset.py
uv run python src/baseline_area.py
uv run python src/baseline_misfiled.py
```
