# Chạy shadow mode cho Streamlit

Chạy các lệnh từ thư mục gốc của repo. File `models/tfidf_component.joblib` được tạo tự động và tất định từ `data/processed/issues.parquet` qua `src/ensure_tfidf_model.py` khi build Docker image hoặc khi predictor API khởi động (không cần huấn luyện thủ công). Tạo `.env` từ `.env.example`; điền `GROQ_API_KEY` của Groq free tier nếu muốn gọi LLM (nếu để trống, `POST /predict` tự động fallback sang TF-IDF và shadow mode có thể chạy với `SHADOW_LLM_POLICY=off`).

## Cấu hình shadow mode

Đặt các biến sau trong `.env` trước khi khởi động predictor.

| Biến | Mặc định | Hành vi |
| --- | --- | --- |
| `SHADOW_LLM_POLICY` | `hybrid` | `hybrid` dùng TF-IDF nếu xác suất cao nhất đạt ngưỡng, còn lại gọi LLM. `llm_all` gửi mọi issue cần dự đoán tới LLM. `off` chỉ dùng TF-IDF. |
| `SHADOW_PROMPT_PATH` | `prompts/component_v2.md` | Đường dẫn tuyệt đối hoặc tương đối với thư mục gốc repo. Với Docker, dùng đường dẫn truy cập được từ container. |
| `SHADOW_MAX_PREDICT` | `20` | Giới hạn số issue được dự đoán nếu request không gửi `max_predict`. Workflow n8n hiện gửi giá trị 20. |
| `SHADOW_MAX_PREDICT_CAP` | `50` | Số dự đoán tối đa mỗi lượt, áp dụng cho cả giới hạn mặc định lẫn `max_predict` trong request. |
| `PREDICTOR_TOKEN` | Trống | Khi đặt token, mọi yêu cầu POST phải gửi cùng giá trị trong header `X-Predictor-Token`. |
| `PREDICTOR_PORT` | `8020` | Cổng trên máy host (chỉ bind `127.0.0.1`) của predictor khi chạy Docker Compose (`127.0.0.1:${PREDICTOR_PORT:-8020}:8000`). |

Predictor đọc ngưỡng từ `dev.tfidf_threshold.threshold` trong `reports/results_ensemble.json`. Nếu thiếu hoặc không hợp lệ, predictor cảnh báo và dùng `0.5`. Kiểm tra giá trị đang dùng qua `GET /health`. Khi hết quota, predictor dùng TF-IDF cho các issue cần LLM còn lại trong lượt và đếm chúng vào `n_quota_fallback`. Trường misfiled để trống nếu không có kết quả LLM.

## Local với SQLite

Để trống `DATABASE_URL` để predictor dùng `data/shadow.db`. Mở hai cửa sổ PowerShell.

```powershell
uv run uvicorn predictor_api:app --app-dir src --host 127.0.0.1 --port 8020 --env-file .env
```

```powershell
$env:N8N_BLOCK_ENV_ACCESS_IN_NODE = 'false'
$env:PREDICTOR_URL = 'http://127.0.0.1:8020'
npx n8n
```

Workflow mặc định dùng `http://localhost:8000` khi `PREDICTOR_URL` trống, nên khi chạy local trên cổng `8020` cần đặt `PREDICTOR_URL='http://127.0.0.1:8020'` trước khi khởi động n8n. Mở n8n tại `http://localhost:5678` và Swagger UI của predictor tại `http://127.0.0.1:8020/docs`.
Nếu dùng `PREDICTOR_TOKEN`, đặt cùng giá trị trong môi trường của tiến trình n8n trước khi khởi động.

## Docker Compose với Postgres

Trong `.env`, điền thêm `POSTGRES_PASSWORD` và `N8N_ENCRYPTION_KEY`. Giữ nguyên khóa mã hóa giữa các lần chạy để n8n tiếp tục đọc được credential đã lưu. Dùng mật khẩu gồm chữ và số để Compose ghép URL mặc định. Nếu dùng ký tự đặc biệt, điền `DATABASE_URL` với mật khẩu đã percent-encode theo dạng `postgresql+psycopg://shadow:<password>@postgres:5432/shadow`.

```powershell
docker compose config --quiet
docker compose up --build -d
```

Mở n8n tại `http://localhost:5678` và predictor API / Swagger UI tại `http://127.0.0.1:8020/docs` (cổng host mặc định `8020` qua `PREDICTOR_PORT`). Trong mạng nội bộ Docker, Compose vẫn đặt `PREDICTOR_URL=http://predictor:8000` cho n8n. Dữ liệu nằm tại `pg_data/` và `n8n_data/`. Compose chỉ mount `prompts/` và `reports/` ở chế độ chỉ đọc (`:ro`) cho predictor — đã bỏ mount `./models:/app/models:ro` để thư mục rỗng trên host không che mất `/app/models/tfidf_component.joblib` vốn được build sẵn vào image bởi `src/ensure_tfidf_model.py`.

## Import và bật workflow

1. Trong n8n, import `n8n/workflows/shadow_mode.json` từ file.
2. Tạo credential **Header Auth** tên `GitHub Read Only`, với tên header `Authorization` và giá trị `Bearer <token>`. Dùng token chỉ đọc public repo và quyền **Issues: Read-only** nếu cấu hình token cho phép chọn quyền. Lưu token trong credential của n8n.
3. Chọn credential vừa tạo cho cả ba node **Read recent issues**, **Read issue** và **Read issue events**. Kiểm tra predictor bằng `Invoke-RestMethod http://127.0.0.1:8020/health`, chạy thử từng nhánh rồi bật lịch.

Nhánh dự đoán lấy 100 issue/PR mới nhất mỗi 30 phút. Predictor lọc PR và nhận giới hạn 20 dự đoán mỗi lượt. Nhánh ground truth chạy lúc 00:00 UTC, lấy tối đa 50 issue cần kiểm tra và đọc toàn bộ các trang sự kiện của từng issue. Workflow tiếp tục với issue kế tiếp khi GitHub không trả được issue hoặc lịch sử nhãn đầy đủ.

## Cập nhật ground truth và xuất báo cáo

Trước khi xuất báo cáo, chạy `scripts/refresh_shadow_gt.py` để cập nhật nhãn do người gắn qua các yêu cầu GitHub `GET` chỉ đọc (tự dùng `GITHUB_TOKEN` hoặc `gh auth token` nếu có; không token vẫn đọc public repo tối đa 60 request/giờ).

Với SQLite local, chạy từ thư mục gốc:

```powershell
uv run python scripts/refresh_shadow_gt.py
uv run python src/shadow_report.py
uv run python src/make_readme_tables.py
```

Với Docker Compose (Postgres), chạy từ máy host:

```sh
docker compose exec -T predictor python scripts/refresh_shadow_gt.py
docker compose exec -T predictor python src/shadow_report.py --stdout > reports/shadow_mode.md
uv run python src/make_readme_tables.py
```

## Giao diện predictor

- `GET /docs` mở Swagger UI tương tác với các ví dụ Streamlit dựng sẵn cho `POST /predict`.
- `GET /health` trả trạng thái, model, phiên bản prompt, `tfidf_loaded`, loại DB, `policy`, `tfidf_threshold` và `config_hash`.
- `POST /predict` dự đoán **stateless** (không ghi hay thay đổi `shadow_store`), nhận `{"title": "...", "body": "...", "policy": "hybrid" | "tfidf_only" | "llm_all"}` và trả đầy đủ `final_component`, `route`, `tfidf_component`, `tfidf_proba`, `llm_component`, `confidence`, `is_misfiled`, `needs_human`, `quota_or_key_fallback` và `latency_ms`. Nếu thiếu `GROQ_API_KEY`, hết quota hoặc lỗi LLM, endpoint tự fallback sang TF-IDF (`route: "tfidf_fallback"`, `quota_or_key_fallback: true`). Khi đặt `PREDICTOR_TOKEN`, endpoint yêu cầu header `X-Predictor-Token`.
- `POST /shadow/run` nhận `{"issues": [...], "max_predict": 20}`.
- `GET /shadow/pending_ground_truth?limit=50` trả `{"issue_numbers": [...]}` từ `shadow_store.pending_ground_truth(limit)`. Hàm chọn issue đã có dự đoán `ok`, ưu tiên issue chưa kiểm tra, rồi đến lượt kiểm tra cũ hơn 7 ngày.
- `POST /shadow/ground_truth` nhận `{"issues": [issue], "events": {"<issue_number>": [...]}}` cho từng issue. Predictor lọc nhãn do người gắn từ lịch sử sự kiện.
- `GET /shadow/stats` tách số issue đã kiểm tra ground truth khỏi số issue có thể chấm component hoặc misfiled. `component_agreement` dùng đề xuất thô của LLM và `final_component_agreement` dùng nhãn được quyết định tự động. Một issue có thể có nhiều hàng theo model và phiên bản prompt.
- Predictor tự bổ sung các cột khi mở cơ sở dữ liệu SQLite hoặc Postgres cũ. Sau khi khởi động lại với cấu hình mới, predictor chấm lại issue nếu hash đã đổi. Một dự đoán thành công mới ghi đè hàng có cùng issue, model và phiên bản prompt.
