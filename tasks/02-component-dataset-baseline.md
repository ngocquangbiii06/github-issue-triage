# Task 02 — Dataset component group + nguồn gốc nhãn + baseline TF-IDF

## Bối cảnh (đã chốt với chủ project 2026-11-17)
- Bài toán chính: dự đoán **component group** của issue (7 nhóm, gộp từ nhãn `feature:*`). Taxonomy đã có ở `src/taxonomy.py` (KHÔNG sửa file này): `GROUP_NAMES`, `GROUP_DESCRIPTIONS`, `LABEL_TO_GROUP`, `group_of()`.
- Chỉ dùng nhãn do **người** gắn: với mỗi nhãn cuối cùng của issue, xét event `labeled` cuối cùng của nhãn đó; nếu actor chứa "bot" (vd. `github-actions[bot]`, do workflow `ai-issue-triage.yml` của Streamlit dùng LLM tự gắn) thì bỏ nhãn đó.
- Bài toán phụ: phát hiện issue **gửi nhầm form** (`template_label` khác nhãn type cuối).
- Dữ liệu: `data/raw/issues.jsonl` (3.000 issue) + `data/raw/events/<n>.json`.

## Yêu cầu
1. `src/build_dataset.py` (sửa, giữ các cột cũ):
   - Thêm cột: `human_feature_labels` (list), `bot_labels` (list nhãn cuối do bot gắn), `component` (= `group_of(human_feature_labels)`: tên nhóm / `"multi"` / None), `text_component`, `misfiled` (bool | None: chỉ có giá trị khi `template_label` và `target` đều có; `target` bỏ qua nếu nhãn type cuối do bot gắn).
   - `text_component` = title + nội dung mọi mục của body, bỏ: heading `### ...`, mục `Checklist`, mục `Debug info`, mục `Is this a regression?`, dòng checklist `- [x] ...`, `_No response_`. Cắt 3.000 ký tự. (Dùng chung hàm tách section đã có.)
   - Chia theo thời gian **trên toàn bộ 3.000 issue**: 80% cũ nhất → dev, 20% mới nhất → test (sắp `created_at`, hòa theo `number`). Ghi `data/processed/split_meta.json` (cutoff, số issue mỗi split, số issue có component mỗi split).
2. `src/label_provenance.py` → `reports/label_provenance.md`: với mỗi họ nhãn `type:`, `feature:`, `area:`: số nhãn cuối do người / do bot, số event bot `labeled`, số nhãn bot gắn bị người gỡ (`unlabeled` bởi non-bot sau khi bot gắn), số issue từng có nhãn `ai-review`. Thêm bảng phân bố `component` theo split (gồm `multi`).
3. `src/baseline_component.py`: chỉ dùng issue có `component` ∈ GROUP_NAMES (bỏ None và "multi").
   - `majority` và TF-IDF(1–2 gram, sublinear_tf, min_df=2) + LogisticRegression(class_weight="balanced"), chọn C ∈ {0.3,1,3,10} bằng 5-fold stratified CV trên dev, fit lại dev, chấm test.
   - Ghi `reports/results_component_baseline.json` (n mỗi lớp dev/test, dev CV macro-F1, test macro-F1, accuracy, per-class P/R/F1, confusion matrix theo thứ tự GROUP_NAMES, latency ms/issue, top 10 term mỗi lớp) và `reports/component_baseline_test_predictions.csv` (number, url, title, component, pred, xác suất lớp dự đoán).
   - Lưu model: `models/tfidf_component.joblib` (thêm `models/` vào `.gitignore`).
4. `src/baseline_misfiled.py`: model type TF-IDF+LR trên `text_clean` (như `src/baseline.py`), train trên dev; điểm misfiled = P(lớp trái với template_label). Chọn ngưỡng tối đa F1 trên dev bằng cross-val predictions (không dùng test). Chấm test: precision, recall, F1, **số mẫu dương thật** trong test. Kèm baseline "không bao giờ báo misfiled". Ghi `reports/results_misfiled_baseline.json`.
5. Đổi classifier LLM từ area sang component:
   - `src/config.py`: bỏ `AREAS`/`AREA_DESCRIPTIONS`, dùng `GROUP_NAMES`/`GROUP_DESCRIPTIONS` từ `taxonomy`; `PROMPT_PATH` → `prompts/component_v1.md`.
   - `src/llm_classifier.py`: field output `area` → `component` (enum = GROUP_NAMES; KHÔNG có "other"). Input ưu tiên `text_component`, rồi `text_clean`, rồi title+body.
   - `prompts/component_v1.md`: chuyển từ `prompts/area_v1.md` (xoá file cũ), chèn danh sách nhóm + mô tả từ taxonomy.
   - Sửa `tests/test_llm_classifier.py` cho phù hợp; vẫn giữ mọi hành vi đã test.
6. `src/baseline.py` là kết quả lịch sử trên snapshot 1.000 issue: thêm docstring ghi rõ, và đổi đường dẫn output để KHÔNG ghi đè `reports/results_baseline.json` / `reports/baseline_test_predictions.csv` nếu chạy lại (vd. hậu tố `_rerun`).
7. Thêm 3–5 câu hỏi phỏng vấn (tiếng Việt, ngắn) vào cuối `LEARN.md` về: lọc nhãn do bot, taxonomy định nghĩa trước, loại "multi", chọn ngưỡng misfiled trên dev.

## Tests PHẢI PASS (`tests/test_dataset.py` + toàn bộ suite)
- Lọc nhãn bot: nhãn có event labeled cuối bởi `github-actions[bot]` bị loại; nhãn bot gắn rồi người gắn lại → giữ.
- `group_of`-based `component`: None / nhóm / multi đúng trên fixture.
- Mọi issue test có (`created_at`, `number`) > mọi issue dev.
- `text_component` không chứa `### `, `I have searched the`, `_No response_`, `Streamlit version:` (từ Debug info).
- `misfiled` đúng trên fixture; None khi thiếu template_label.
- Ngưỡng misfiled chọn từ dev (test bằng mock: hàm chọn ngưỡng không nhận dữ liệu test).
```
uv run pytest tests -q -p no:cacheprovider
```
## Người review chạy thật
```
uv run python src/build_dataset.py
uv run python src/label_provenance.py
uv run python src/baseline_component.py
uv run python src/baseline_misfiled.py
```
