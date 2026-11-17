# PLAN — GitHub Issue Triage (streamlit/streamlit)

Portfolio project xin thực tập AI Automation. Nâng cấp project Ticket Triage (n8n + LLM) từ dữ liệu tự tạo lên **issue thật, nhãn thật** của repo `streamlit/streamlit`.

## Ràng buộc (bắt buộc giữ)
- Không làm giả dữ liệu / số liệu. Mọi con số trong README phải do script trong repo sinh ra. Ghi rõ cái gì **đã đo**, cái gì **chưa đo**.
- Không commit secret: key nằm trong `.env` (đã có trong `.gitignore`), mẫu ở `.env.example`. Agent **không đọc, không in** giá trị key.
- Không push / publish / đăng gì lên GitHub khi chủ project chưa cho phép. Shadow mode **chỉ đọc** repo Streamlit.
- Budget API trả phí = 0. LLM: **Groq free tier**.
- Chỉnh prompt chỉ trên tập **dev**; chấm tập **test đúng 1 lần**.
- Mỗi phần xong: thêm 3–5 câu hỏi phỏng vấn + trả lời ngắn vào `LEARN.md`.

## Cách làm việc (từ 2026-11-17)
- Claude Code = đầu não: viết spec trong `tasks/NN-*.md`, giao cho Codex, review, chạy test, kiểm tra số liệu, commit local.
- Thợ: Codex CLI: `codex exec -s workspace-write -C <project> "<prompt trỏ tới tasks/NN-*.md>"`.
  - Sandbox `workspace-write`: chỉ ghi trong project, **không có mạng** → Codex viết code + test offline (mock). Lệnh chạy thật (GitHub API, Groq) do Claude chạy.
- Mỗi task: tối đa 3 vòng sửa. Quá 3 vòng → dừng, báo chủ project.
- Codex hết hạn mức → chủ project dán spec sang Antigravity, xong báo Claude kiểm tra.
- Đạt → commit local (không push).

## Môi trường (đo 2026-11-17)
- Windows 11, Git Bash + PowerShell. Python 3.14 qua `uv` (`uv run ...`). Node 24. pytest (dev dep).
- `gh` đã đăng nhập (script lấy token qua `gh auth token`). Codex CLI 0.169.0.
- **Chưa có Docker** → task 05 cần chủ project cài Docker Desktop.

## Phát hiện #1 (đã đo, data 1.000 issue đóng mới nhất, tạo 2024-11-24 → 2026-11-14)
Nhãn `type:bug` / `type:enhancement` **không phải do maintainer gắn**: template `bug_report.yml` tự gắn `type:bug`, `feature_request.yml` tự gắn `type:enhancement`.
- 918/1000 nhãn type được tác giả issue gắn lúc tạo (qua form). Nhãn form đúng với nhãn cuối **95,2%** (891 issue có cả hai); maintainer chỉ sửa 4,8% (41 bug→enhancement, 2 enhancement→bug).
- 922/1000 body có heading riêng của form → model đọc body đầy đủ học heading là đủ (leakage).
- Kết quả test (187 issue, 144 bug / 43 enhancement, chấm 1 lần, `reports/results_baseline.json`):

| model | dev CV macro-F1 | test macro-F1 | test acc | bắt được issue gửi nhầm form |
|---|---|---|---|---|
| luôn đoán bug | – | 0.435 | 0.770 | 0/8 |
| tin nhãn form | – | 0.859 | 0.914 | 0/8 |
| TF-IDF+LR, text đầy đủ (có leakage) | 0.945 | 0.870 | 0.914 | 0/8 |
| TF-IDF+LR, title+Summary (không leakage) | 0.857 | 0.806 | 0.872 | 3/8 |

⇒ Phân loại bug/enhancement gần như không có giá trị thực tế. Giữ làm finding. **Bài toán chính đổi sang `area:*`**, phụ là **phát hiện issue gửi nhầm form**.

## Kế hoạch task (bài toán mới)
| # | Task | Ai làm | Trạng thái |
|---|---|---|---|
| 01 | `tasks/01-fetch-more.md` — lấy ~3.000 issue đóng, resume được, metadata, test offline | Codex code, Claude chạy thật | ⏳ chưa giao |
| — | **Điểm dừng**: báo chủ project số issue theo từng area → chốt K area | Claude + chủ project | |
| 02 | `tasks/02-area-dataset-baseline.md` — dataset area (top-K + other), chia theo thời gian, baseline TF-IDF, baseline misfiled | Codex | ⏳ |
| 03 | `tasks/03-llm-classifier.md` — client Groq: JSON schema, retry, cache, needs_human | Codex | ⏳ |
| 04 | `tasks/04-llm-eval.md` — chỉnh prompt trên dev, khoá test chạy 1 lần, so F1/chi phí/độ trễ | Codex code, Claude chạy thật | ⏳ |
| 05 | `tasks/05-shadow-mode.md` — predictor API + n8n workflow + Postgres, docker-compose, chỉ đọc GitHub | Codex | ⏳ |
| 06 | `tasks/06-readme-demo.md` — README (sơ đồ, kết quả thật, phân tích lỗi, hạn chế), script demo | Codex + Claude | ⏳ |

Spec task sau có thể được chỉnh khi có kết quả task trước (vd. K area, chọn model Groq).

## Trạng thái (cập nhật cuối mỗi phần)
- 2026-11-17: Xong ngày 1 cũ: fetch 1.000 issue (`src/fetch_issues.py`, bỏ 6.370 PR), EDA (`reports/eda.md`), baseline type (`src/baseline.py`). Phát hiện leakage → đổi bài toán. Đã viết spec tasks/01–06. **Tiếp theo: giao task 01 cho Codex.**
