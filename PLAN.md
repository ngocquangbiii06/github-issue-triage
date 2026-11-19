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

## Phát hiện #2 (đã đo, 3.000 issue đóng, tạo 2022-03-10 → 2026-11-14, bỏ 9.374 PR)
Streamlit **đã có AI triage**: `.github/workflows/ai-issue-triage.yml` chạy khi maintainer gắn nhãn `ai-review`. Một LLM (Cursor CLI) đề xuất nhãn `type:*`, `feature:*`, `area:*`, rồi `github-actions[bot]` tự gắn luôn.
- 213 issue từng có nhãn `ai-review`.
- Nhãn cuối do bot gắn: area 175/577 (30%), feature 268/2.292, type 82/3.012. Người chỉ gỡ 2 (area), 3 (feature), 8 (type) nhãn bot đã gắn.
- ⇒ Ground truth phải **chỉ dùng nhãn người gắn**, nếu không là học lại output của một LLM khác.
- Area do người gắn chỉ còn 359 issue; chia theo thời gian thì test có lớp chỉ 2–3 mẫu → không đủ.

## Groq — hạn mức đo thật (header response, 2026-11-18)
- `openai/gpt-oss-20b`, `openai/gpt-oss-120b`: `x-ratelimit-limit-requests: 1000` (theo ngày), `x-ratelimit-limit-tokens: 8000` (theo phút). Token/ngày không có trong header (docs nói 200K — chưa xác minh).
- `llama-3.1-8b-instant`: 404, tài khoản không có quyền.
- Call thử: prompt 111 token, completion 31–35 token; latency 0,8–1,7 s.

## Quyết định 2026-11-17 (chủ project chốt)
Bài toán chính = **component group**: gộp 110 nhãn `feature:*` (chỉ nhãn người gắn) thành 7 nhóm, định nghĩa theo **tên nhãn** trước khi chạy model (`src/taxonomy.py`): data_display, charts_media, input_widgets, layout_navigation, text_status_theming, runtime_state, platform_integration. Issue thuộc ≥2 nhóm = `multi` → loại khỏi đánh giá nhưng có đếm.
Đo sơ bộ (chia 80/20 theo thời gian trên các issue có nhãn feature): 1.620 issue, dev 1.296 / test 324; test mỗi nhóm 20–70 mẫu, `multi` 36. (Số chính thức do `src/build_dataset.py` sinh ra ở task 02.)

## Kế hoạch task (bài toán mới)
| # | Task | Ai làm | Trạng thái |
|---|---|---|---|
| 01 | `tasks/01-fetch-more.md` — lấy ~3.000 issue đóng, resume được, metadata, test offline | Codex code, Claude chạy thật | ✅ commit bfaea6e |
| — | Điểm dừng: chốt bài toán → component group (xem Quyết định) | chủ project | ✅ |
| 02 | `tasks/02-component-dataset-baseline.md` — dataset component, nguồn gốc nhãn, baseline TF-IDF, baseline misfiled, đổi classifier sang component | Codex | ✅ |
| 03 | `tasks/03-llm-classifier.md` — client Groq: JSON schema, retry, cache, needs_human | Codex | ✅ commit 9a2062a (chưa chạy API thật) |
| 04 | `tasks/04-llm-eval.md` — chỉnh prompt trên dev, khoá test chạy 1 lần, so F1/chi phí/độ trễ | Codex code, Claude chạy thật | ✅ test xong 2026-11-19 |
| 05 | `tasks/05-shadow-mode.md` — predictor API + n8n workflow + Postgres, docker-compose, chỉ đọc GitHub | Codex | ✅ đang chạy, N=10 |
| 06 | `tasks/06-readme-demo.md` — README (sơ đồ, kết quả thật, phân tích lỗi, hạn chế), script demo | Codex + Claude | ✅ số thật đã điền |

Spec task sau có thể được chỉnh khi có kết quả task trước (vd. K area, chọn model Groq).

## Trạng thái (cập nhật cuối mỗi phần)
- 2026-11-17: Xong ngày 1 cũ: fetch 1.000 issue (`src/fetch_issues.py`, bỏ 6.370 PR), EDA (`reports/eda.md`), baseline type (`src/baseline.py`). Phát hiện leakage → đổi bài toán. Đã viết spec tasks/01–06.
- 2026-11-17 (tối): Task 01 xong (3.000 issue). Phát hiện #2 (AI triage của Streamlit gắn nhãn). Chốt bài toán component group, viết `src/taxonomy.py`. Task 03 xong (offline). **Đang: task 02.** Chưa có `.env` (cần GROQ_API_KEY trước task 04). Chưa có Docker (task 05).
  - Lệnh Codex chuẩn (từ 2026-11-18): `codex exec -m gpt-6.2-sol -c service_tier='"fast"' -c model_reasoning_effort='"high"' -s workspace-write -C <project> "<prompt>" < /dev/null`.
  - Lưu ý kỹ thuật: chạy `codex exec` nền phải thêm `< /dev/null`, nếu không Codex treo ở "Reading additional input from stdin". Script print tiếng Việt cần `PYTHONUTF8=1` hoặc `sys.stdout.reconfigure(encoding="utf-8")`.
- 2026-11-18: Xong & commit task 02 (TF-IDF component test macro-F1 0,771, n=257; misfiled TF-IDF P 0,057/R 0,412, 17 dương), 03, 04, 05a, 05b, 06a, 07. Groq key OK. Docker đã cài nhưng chủ project chưa mở Docker Desktop.
  - Dev LLM (`gpt-oss-20b`, 70 issue seed 42): v1 macro-F1 0,665; v2 (quy tắc "theo element, không theo triệu chứng" + danh sách st.* mỗi nhóm) 0,892. v2 viết SAU khi xem lỗi của chính mẫu này → đang kiểm lại trên mẫu dev mới seed 7 (v1 vs v2).
  - Seed 7 (mẫu dev mới, trùng 8 issue với seed 42): v1 0,709 (70 issue); v2 dừng ở 44/70 vì hết quota token ngày; trên cùng 44 issue: v1 0,763 vs v2 0,920 → **chọn v2**.
  - Ensemble dev (108 issue, TF-IDF out-of-fold): tfidf 0,843; llm 0,914; tfidf_threshold t=0,50 → 0,952; agree_or_human coverage 0,843, auto F1 0,968 (t chọn trên chính dev → lạc quan).
  - **TEST ĐÃ KHOÁ** (`reports/llm_test_lock.json`): component_v2 + gpt-oss-20b, commit c69f6cc. Chạy nền vòng lặp thử lại 30 phút (`logs/eval-test.log`). Nếu tiến trình chết: chạy lại đúng lệnh `uv run python src/eval_llm.py --split test --prompt prompts/component_v2.md --model openai/gpt-oss-20b` (resume). KHÔNG sửa config.py / llm_classifier.py / taxonomy.py / prompts/component_v2.md cho tới khi test complete.
  - Cấu hình chấm test đã đóng băng: `reports/frozen_test_config.json` (hash prompt/dataset/TF-IDF, ensemble tfidf_threshold t=0,50).
  - Docker: postgres + n8n 2.48.4 + predictor chạy (`docker compose ps`). Workflow `shadow_mode_noauth.json` đã publish trong n8n (chưa có GitHub token; bản có token chờ chủ project dán token vào credential "GitHub Read Only").
  - Code review (Codex, `logs/codex-review-r1.log`, 19 phát hiện) → task 09. Codex HẾT HẠN MỨC giữa task 09 lúc 13:05 (mở lại 16:28): test mới đã viết nhưng code chưa → 31 test fail, CHƯA commit. Đã hẹn Codex làm tiếp lúc 16:35. Nếu Codex vẫn hết: dán `tasks/09-review-fixes.md` sang Antigravity, nói rõ test mới đã có trong worktree.
  - Task 09 XONG (commit 9622a18): test do Codex viết, code do Gemini 4 Hydrogen viết (2 vòng), 162 test pass. Predictor bật `PREDICTOR_TOKEN` (401 nếu thiếu), workflow no-auth đã nạp lại + publish.
  - Thứ tự thợ dự phòng: Codex `gpt-6.2-sol` → Antigravity `agy` model `gemini-4-argon-high` → `gemini-4-hydrogen-high`.
  - Antigravity CLI (`~/.gemini/bin/agy.exe`, v1.5.9): `--mode auto` không có cho tài khoản; Argon treo (2026-11-18 chiều); headless chỉ dùng `--mode accept-edits --sandbox` (SỬA FILE, KHÔNG CHẠY SHELL). KHÔNG cấp quyền shell: thử `permissions.deny` cho `git commit` thì agent vẫn tự chạy lại ngoài sandbox và commit được (đã gỡ commit thử). Người review tự chạy test, gửi lỗi qua `agy -c -p ...`.
  - Hạn mức token/ngày thật: ~320K token đã dùng trước khi bị chặn (không có header TPD).
  - Tiếp theo: chọn prompt → chạy test 1 lần (`eval_llm.py --split test --prompt ...`, resume được) → `ensemble.py`, `compare.py`, `error_analysis.py`, `make_readme_tables.py` → shadow mode chạy thật.
  - Nếu Claude hết lượt giữa task 02: chạy `uv run pytest tests -q -p no:cacheprovider`, rồi 4 lệnh "Người review chạy thật" trong spec, kiểm tra số trong `reports/` khớp với dữ liệu, sau đó commit.
- 2026-11-19: **TEST LLM XONG (257/257)**. Vòng lặp nền chết đêm 18/11 ở 75/257 (`fork: Resource temporarily unavailable` trên Git Bash) và Docker stack cũng dừng (exit 255) → chạy lại, xong trong ~20 phút khi quota đầy.
  - Kết quả test (đo 1 lần, cấu hình khoá): TF-IDF 0,771 / LLM 0,867 / hybrid t=0,50 0,865 macro-F1 (hybrid gọi LLM 82/257 = 31,9%). Bootstrap ghép cặp LLM−TF-IDF +0,096 [+0,033; +0,163], McNemar p=0,003; LLM−hybrid +0,002 [−0,041; +0,047]. agree_or_human: tự động 80,2%, accuracy 0,947. Sensitivity (242 issue nhãn người xác nhận): LLM 0,859, TF-IDF 0,782. Misfiled LLM P 0,111/R 0,300 (10 dương, không ổn định).
  - LLM confidence không hiệu chỉnh: 257/257 ≥ 0,6, ca sai trung vị 0,9 → needs_human không bật lần nào.
  - Đã chạy `ensemble.py`, `compare.py`, `significance.py` (mới), `error_analysis.py` (+ nhận xét tay ở `reports/error_analysis_notes.md`, tự gộp khi chạy lại), `make_figures.py`, `make_readme_tables.py`. README + `scripts/demo.md` đã có số thật. 165 test pass.
  - Shadow: 10 dự đoán (7 tfidf, 3 llm), 0 có nhãn người → agreement CHƯA ĐO. Stack đã bật lại 2026-11-19 ~13:50Z; để chạy thêm vài ngày rồi `docker compose exec -T predictor python src/shadow_report.py --stdout > reports/shadow_mode.md` + `make_readme_tables.py`.
  - Còn lại (tuỳ chọn): GitHub token read-only cho n8n; chờ shadow có ground truth; không push khi chủ project chưa cho phép.

