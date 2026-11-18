# Task 06a — Khung README + bộ sinh bảng số liệu + kịch bản demo (song song)

Đọc `PLAN.md` (Phát hiện #1, #2, Quyết định) và `tasks/06-readme-demo.md`. Task này dựng khung; số liệu thật sẽ được điền tự động khi các task khác chạy xong.

## Làm
1. `src/make_readme_tables.py`:
   - Đọc các file JSON trong `reports/` nếu tồn tại: `results_baseline.json` (type, lịch sử), `results_component_baseline.json`, `results_misfiled_baseline.json`, `results_llm_test.json`, `data/raw/fetch_meta.json`, `data/processed/split_meta.json`, `reports/label_provenance.md` (chỉ link), `reports/shadow_mode.md` (chỉ link + dòng "N issue" nếu có).
   - Mỗi khối số liệu nằm giữa marker riêng trong README: `<!-- AUTO:data -->…<!-- /AUTO:data -->`, `AUTO:type_finding`, `AUTO:component_results`, `AUTO:misfiled_results`, `AUTO:shadow`. Thiếu file nguồn → khối ghi `_Chưa đo (thiếu reports/xxx.json)._` — tuyệt đối không bịa số.
   - Đọc JSON phòng thủ: field thiếu → "n/a". Hàm `render_*` thuần, nhận dict, trả markdown; `main()` thay nội dung giữa marker (giữ nguyên phần còn lại của README). Format số: 3 chữ số thập phân, giữ nguyên giá trị (không làm tròn kiểu khác ngoài format).
   - Schema `results_baseline.json` đã có sẵn trong repo — đọc file thật để viết `render_type_finding`. Với các file chưa tồn tại, giả định keys hợp lý (macro-F1 `test_macro_f1`, `dev_cv_macro_f1`, `per_class`, `n_test`...) và ghi rõ trong docstring để chỉnh sau.
2. `README.md` (tiếng Anh, ngắn gọn, có thể kèm 1 dòng tóm tắt tiếng Việt):
   - Tiêu đề + 1 đoạn TL;DR (không chứa số cứng — số nằm trong khối AUTO).
   - Problem & why Streamlit; Architecture (Mermaid: GitHub REST → fetch → dataset → TF-IDF/LLM (Groq) → eval; shadow: n8n schedule → GitHub GET → predictor → Postgres/SQLite; nhấn mạnh read-only).
   - Data (AUTO:data); Finding 1 — template labels leak (AUTO:type_finding + giải thích); Finding 2 — Streamlit's own AI triage applies labels → human-only ground truth; Component taxonomy (bảng 7 nhóm lấy từ `src/taxonomy.py` — được phép sinh tự động khối `AUTO:taxonomy`); Results (AUTO:component_results, AUTO:misfiled_results); Error analysis (link `reports/error_analysis.md`); Shadow mode (AUTO:shadow); Limitations (closed-issues survivorship bias, small misfiled sample, taxonomy is ours, free-tier quota, labels may be wrong); Measured vs not measured (bảng, mục chưa đo ghi rõ); Reproduce (lệnh `uv run ...` theo thứ tự); Repo layout.
3. `scripts/demo.md`: kịch bản quay 2–3 phút (cảnh, lệnh, màn hình, lời thoại ngắn tiếng Việt).
4. Câu hỏi phỏng vấn (3–5, tiếng Việt) → `tasks/learn/06a.md`.

## KHÔNG đụng
Mọi file trong `src/` trừ `src/make_readme_tables.py`; `tests/` trừ `tests/test_readme.py`; `LEARN.md`, `.gitignore`, `pyproject.toml`, `uv.lock`, `n8n/`, `docker-compose.yml`, `Dockerfile`, `scripts/run_local_shadow.md`. Hai agent khác đang làm song song.

## Tests PHẢI PASS
`tests/test_readme.py`: README giả trong tmp_path; marker được thay, phần ngoài marker giữ nguyên; thiếu file → "Chưa đo"; mọi số trong khối AUTO đều xuất hiện trong JSON nguồn fixture; chạy 2 lần cho cùng kết quả (idempotent).
```
uv run pytest tests/test_readme.py -q -p no:cacheprovider
```
