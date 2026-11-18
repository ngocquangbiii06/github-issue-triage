# Kịch bản demo GitHub Issue Triage

Thời lượng khoảng 2 phút 35 giây. Mở sẵn README đã render, terminal tại thư mục gốc và workflow n8n. Chuẩn bị report nào đã có để chuyển cảnh nhanh. Nếu một report còn thiếu, quay trạng thái `Chưa đo` trong README. Giữ các màn hình cấu hình và thông tin xác thực ngoài khung hình.

| Thời gian | Màn hình và thao tác | Lời thoại |
| --- | --- | --- |
| 0:00–0:25 | Mở đầu README và sơ đồ benchmark. Trỏ vào hai nhánh TF-IDF và Groq. | “Dự án này định tuyến issue của Streamlit theo nhóm thành phần và gắn cờ issue có thể gửi nhầm form. Mình dùng dữ liệu issue thật để đánh giá hai cách dự đoán.” |
| 0:25–0:55 | Cuộn đến Finding 1 và Finding 2. Chỉ các dòng full text, title and summary và misfiled caught. | “Heading do form thêm sẵn có thể làm lộ nhãn loại issue. Streamlit cũng có bot tự gắn nhãn, nên mình xem sự kiện gắn nhãn và lấy nhãn do người gắn làm ground truth.” |
| 0:55–1:30 | Chạy lệnh cập nhật README bên dưới. Quay bảng taxonomy rồi đến Results. Nếu có report phân tích lỗi, mở một dòng để chỉ nhãn thật và dự đoán. | “Mình chia theo thời gian, dùng nhóm issue cũ để chỉnh mô hình và nhóm mới hơn để chấm. Bảng lấy trực tiếp từ report. Với bài toán nhầm form, mình xem cả số ca dương thật bên cạnh precision và recall.” |
| 1:30–2:10 | Mở workflow n8n hoặc xem `n8n/workflows/shadow_mode.json` khi workflow chưa chạy. Chỉ bước GitHub GET, bước gọi predictor và sơ đồ lưu DB. Nếu đã có dữ liệu, mở `reports/shadow_mode.md`. | “n8n định kỳ đọc issue từ GitHub và gửi dữ liệu đến predictor. Predictor lưu dự đoán trong cơ sở dữ liệu để so với nhãn do người gắn sau này. Quyền truy cập GitHub chỉ dùng để đọc.” |
| 2:10–2:35 | Chạy lệnh kiểm thử bên dưới. Quay kết quả và mục Measured vs. not measured. | “Lệnh kiểm thử chạy offline và kiểm tra số trong README theo nguồn. Benchmark đo hiệu năng dự đoán. Tác động lên khối lượng công việc của maintainer vẫn chưa được đo.” |

```sh
uv run python src/make_readme_tables.py
uv run pytest tests/test_readme.py -q -p no:cacheprovider
```
