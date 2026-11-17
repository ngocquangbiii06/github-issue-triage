# Quy tắc chung cho mọi task (thợ: Codex / Antigravity / người)

- Đọc `PLAN.md` trước. Code Python trong `src/`, test trong `tests/`. Chạy bằng `uv run ...` (Python 3.14, deps trong `pyproject.toml`; cần thêm thư viện thì `uv add`, ghi lý do trong tóm tắt).
- **Không gọi mạng trong test.** Mọi test dùng mock/fixture. Lệnh chạy thật (GitHub API, Groq) do người review chạy.
- **Không bịa số liệu.** Không viết con số kết quả nào vào README/report bằng tay; report phải do script sinh ra từ dữ liệu.
- Không đọc/in/ghi giá trị trong `.env`. Đọc key qua `os.getenv` sau `load_dotenv()`. Không commit `.env`, `data/raw/`.
- Không sửa `data/raw/`, `reports/results_baseline.json`, `reports/eda.md` (kết quả đã đo) trừ khi spec cho phép.
- Không `git commit`, không `git push` — người review sẽ commit.
- Comment/docstring tiếng Việt hoặc tiếng Anh đều được; giữ code ngắn, dễ đọc.
- Xong việc: in tóm tắt (file đã tạo/sửa, cách chạy, điều gì chưa làm được).
