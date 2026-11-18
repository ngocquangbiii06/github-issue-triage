# Task 08 — Hình cho README (chỉ từ dữ liệu/report đã có)

## Làm
`src/make_figures.py` → PNG trong `reports/figures/` (matplotlib, dpi 150, chữ tiếng Anh, nền trắng, đọc rõ ở chiều rộng 800px):
1. `component_split.png`: cột ngang số issue mỗi component (dev vs test), thêm `multi`; nguồn `data/processed/issues.parquet`.
2. `label_provenance.png`: cột chồng human / bot / unknown cho họ `type:`, `feature:`, `area:` — tính lại từ `data/raw/issues.jsonl` + events bằng đúng hàm của `src/label_provenance.py` (import, không viết lại logic). Nếu `data/raw/` không có → bỏ qua hình này với cảnh báo.
3. `confusion_tfidf.png`: heatmap confusion matrix (chuẩn hoá theo hàng, ghi số đếm trong ô) từ `reports/results_component_baseline.json` (thứ tự nhãn theo `labels`).
4. `confusion_llm.png`: tương tự từ `reports/results_llm_test.json` nếu file tồn tại; không có → bỏ qua, không lỗi.
5. `dev_prompt_runs.png`: cột macro-F1 theo từng file `reports/llm_dev_runs/*.json` (nhãn = prompt_version + seed/sample), kèm đường ngang TF-IDF dev CV macro-F1 từ `results_component_baseline.json`.
- Hàm vẽ nhận dữ liệu đã chuẩn bị (dict/DataFrame) để test được; `main()` lo đọc file.
- Cập nhật `src/make_readme_tables.py`: thêm khối `AUTO:figures` chèn link ảnh nào tồn tại (không tồn tại thì không chèn); thêm marker vào README ngay dưới mục "Results" (chỉ thêm marker + 1 dòng mô tả, không sửa chỗ khác của README).
- Câu hỏi phỏng vấn (3) → `tasks/learn/08.md`.

## KHÔNG đụng
`src/eval_llm.py`, `src/llm_classifier.py`, `src/config.py`, `prompts/`, `reports/llm_dev_runs/`, `data/cache/`, `LEARN.md`, `PLAN.md`, `pyproject.toml`, `uv.lock`. Không gọi mạng.

## Tests PHẢI PASS
`tests/test_figures.py`: mỗi hàm vẽ tạo file PNG khác rỗng từ fixture nhỏ (tmp_path); thiếu file nguồn → bỏ qua không lỗi; khối AUTO:figures chỉ chứa ảnh tồn tại. Cộng toàn suite.
```
uv run pytest tests -q -p no:cacheprovider
```
Sau khi pass, chạy thật `uv run python src/make_figures.py` (local, không mạng) để sinh hình.
