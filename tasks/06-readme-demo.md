# Task 06 — README + script demo

## Mục tiêu
README đủ để nhà tuyển dụng hiểu trong 2 phút và tái tạo được kết quả.

## Yêu cầu
- `src/make_readme_tables.py`: sinh các bảng kết quả từ `reports/*.json` vào giữa các marker `<!-- RESULTS:START -->`/`<!-- RESULTS:END -->` trong README. **Không gõ số bằng tay.**
- README gồm: bài toán & lý do chọn Streamlit; sơ đồ kiến trúc (Mermaid); dữ liệu (nguồn, số lượng, cách chia theo thời gian); **Phát hiện #1** (leakage nhãn type — từ PLAN.md); kết quả area + misfiled (baseline vs LLM, macro-F1, latency, chi phí); phân tích lỗi (link `reports/error_analysis.md`); shadow mode (N issue thật lấy từ `reports/shadow_mode.md`); hạn chế; cách chạy lại; mục "Đã đo / Chưa đo".
- `scripts/demo.md`: kịch bản quay demo 2–3 phút (từng cảnh, lệnh chạy, màn hình cần quay).
- Kiểm: mọi con số trong README phải xuất hiện trong một file `reports/*`.

## Tests PHẢI PASS
- `tests/test_readme.py`: chạy `make_readme_tables.py` trên fixture → marker được thay; mọi số thập phân trong khối RESULTS đều có trong file JSON nguồn.
```
uv run pytest tests -q
```
