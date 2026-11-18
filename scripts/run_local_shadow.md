# Chạy shadow mode cho Streamlit

Chạy các lệnh từ thư mục gốc của repo sau khi tạo `models/tfidf_component.joblib` theo task 02. Tạo `.env` từ `.env.example` và điền `GROQ_API_KEY` của Groq free tier để dùng LLM.

## Cấu hình shadow mode

Đặt các biến sau trong `.env` trước khi khởi động predictor.

| Biến | Mặc định | Hành vi |
| --- | --- | --- |
| `SHADOW_LLM_POLICY` | `hybrid` | `hybrid` dùng TF-IDF nếu xác suất cao nhất đạt ngưỡng, còn lại gọi LLM. `llm_all` gửi mọi issue cần dự đoán tới LLM. `off` chỉ dùng TF-IDF. |
| `SHADOW_PROMPT_PATH` | `prompts/component_v2.md` | Đường dẫn tuyệt đối hoặc tương đối với thư mục gốc repo. Với Docker, dùng đường dẫn truy cập được từ container. |
| `SHADOW_MAX_PREDICT` | `20` | Giới hạn số issue được dự đoán nếu request không gửi `max_predict`. Workflow n8n hiện gửi giá trị 20. |
| `SHADOW_MAX_PREDICT_CAP` | `50` | Số dự đoán tối đa mỗi lượt, áp dụng cho cả giới hạn mặc định lẫn `max_predict` trong request. |
| `PREDICTOR_TOKEN` | Trống | Khi đặt token, mọi yêu cầu POST phải gửi cùng giá trị trong header `X-Predictor-Token`. |

Predictor đọc ngưỡng từ `dev.tfidf_threshold.threshold` trong `reports/results_ensemble.json`. Nếu thiếu hoặc không hợp lệ, predictor cảnh báo và dùng `0.5`. Kiểm tra giá trị đang dùng qua `GET /health`. Khi hết quota, predictor dùng TF-IDF cho các issue cần LLM còn lại trong lượt và đếm chúng vào `n_quota_fallback`. Trường misfiled để trống nếu không có kết quả LLM.

## Local với SQLite

Để trống `DATABASE_URL` để predictor dùng `data/shadow.db`. Mở hai cửa sổ PowerShell.

```powershell
uv run uvicorn predictor_api:app --app-dir src --host 127.0.0.1 --port 8000 --env-file .env
```

```powershell
$env:N8N_BLOCK_ENV_ACCESS_IN_NODE = 'false'
$env:PREDICTOR_URL = 'http://127.0.0.1:8000'
npx n8n
```

Workflow dùng `http://localhost:8000` khi `PREDICTOR_URL` trống. Mở n8n tại `http://localhost:5678`.
Nếu dùng `PREDICTOR_TOKEN`, đặt cùng giá trị trong môi trường của tiến trình n8n trước khi khởi động.

## Docker Compose với Postgres

Trong `.env`, điền thêm `POSTGRES_PASSWORD` và `N8N_ENCRYPTION_KEY`. Giữ nguyên khóa mã hóa giữa các lần chạy để n8n tiếp tục đọc được credential đã lưu. Dùng mật khẩu gồm chữ và số để Compose ghép URL mặc định. Nếu dùng ký tự đặc biệt, điền `DATABASE_URL` với mật khẩu đã percent-encode theo dạng `postgresql+psycopg://shadow:<password>@postgres:5432/shadow`.

```powershell
docker compose config --quiet
docker compose up -d
```

Mở n8n tại `http://localhost:5678`. Compose đặt `PREDICTOR_URL=http://predictor:8000` cho n8n. Dữ liệu nằm tại `pg_data/` và `n8n_data/`. Compose mount `models/`, `prompts/` và `reports/` ở chế độ chỉ đọc cho predictor.

## Import và bật workflow

1. Trong n8n, import `n8n/workflows/shadow_mode.json` từ file.
2. Tạo credential **Header Auth** tên `GitHub Read Only`, với tên header `Authorization` và giá trị `Bearer <token>`. Dùng token chỉ đọc public repo và quyền **Issues: Read-only** nếu cấu hình token cho phép chọn quyền. Lưu token trong credential của n8n.
3. Chọn credential vừa tạo cho cả ba node **Read recent issues**, **Read issue** và **Read issue events**. Kiểm tra predictor bằng `Invoke-RestMethod http://127.0.0.1:8000/health`, chạy thử từng nhánh rồi bật lịch.

Nhánh dự đoán lấy 100 issue/PR mới nhất mỗi 30 phút. Predictor lọc PR và nhận giới hạn 20 dự đoán mỗi lượt. Nhánh ground truth chạy lúc 00:00 UTC, lấy tối đa 50 issue cần kiểm tra và đọc toàn bộ các trang sự kiện của từng issue. Workflow tiếp tục với issue kế tiếp khi GitHub không trả được issue hoặc lịch sử nhãn đầy đủ.

## Xuất báo cáo

Với SQLite local, chạy `uv run python src/shadow_report.py` từ thư mục gốc. Với Compose, chạy lệnh sau trên máy host để đọc Postgres từ container và ghi Markdown trên host.

```sh
docker compose exec -T predictor python src/shadow_report.py --stdout > reports/shadow_mode.md
```

## Giao diện predictor

- `POST /shadow/run` nhận `{"issues": [...], "max_predict": 20}`.
- `GET /shadow/pending_ground_truth?limit=50` trả `{"issue_numbers": [...]}` từ `shadow_store.pending_ground_truth(limit)`. Hàm chọn issue đã có dự đoán `ok`, ưu tiên issue chưa kiểm tra, rồi đến lượt kiểm tra cũ hơn 7 ngày.
- `POST /shadow/ground_truth` nhận `{"issues": [issue], "events": {"<issue_number>": [...]}}` cho từng issue. Predictor lọc nhãn do người gắn từ lịch sử sự kiện.
- `GET /shadow/stats` tách số issue đã kiểm tra ground truth khỏi số issue có thể chấm component hoặc misfiled. `component_agreement` dùng đề xuất thô của LLM và `final_component_agreement` dùng nhãn được quyết định tự động. Một issue có thể có nhiều hàng theo model và phiên bản prompt.
- Predictor tự bổ sung các cột khi mở cơ sở dữ liệu SQLite hoặc Postgres cũ. Sau khi khởi động lại với cấu hình mới, predictor chấm lại issue nếu hash đã đổi. Một dự đoán thành công mới ghi đè hàng có cùng issue, model và phiên bản prompt.
