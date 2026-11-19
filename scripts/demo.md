# Kịch bản demo GitHub Issue Triage

Thời lượng khoảng 2 phút 45 giây. Mở sẵn README đã render, terminal tại thư mục gốc và workflow n8n (`http://localhost:5678`). Giữ màn hình cấu hình và thông tin xác thực ngoài khung hình. Mọi con số dưới đây đã đo; con số nào chưa đo thì nói rõ là chưa đo.

| Thời gian | Màn hình và thao tác | Lời thoại |
| --- | --- | --- |
| 0:00–0:20 | Mở đầu README và sơ đồ kiến trúc. | “Dự án này định tuyến issue thật của Streamlit vào 7 nhóm thành phần và gắn cờ issue gửi nhầm form. Mình so một mô hình TF-IDF rẻ với một LLM chạy free tier trên Groq.” |
| 0:20–0:50 | Cuộn đến Finding 1 và Finding 2. Chỉ dòng “Use the form label” 0.859 và cột Misfiled caught 0/8. | “Lúc đầu mình định đoán bug hay feature, nhưng form của Streamlit tự gắn nhãn loại. Chép nhãn form đã được 0.859, nên bài toán đó bị lộ nhãn. Streamlit còn có bot AI tự gắn nhãn, nên mình đọc lịch sử event và chỉ lấy nhãn do người gắn làm ground truth.” |
| 0:50–1:35 | Đến Results. Chỉ bảng component (TF-IDF 0.771, LLM 0.867), rồi bảng ý nghĩa thống kê và đoạn Hybrid routing. | “Chia theo thời gian: issue cũ dùng để chỉnh prompt, 257 issue mới chỉ chấm đúng một lần, cấu hình khoá trước. LLM hơn TF-IDF khoảng 10 điểm macro-F1, khoảng tin cậy không chứa 0. Bản lai chạy TF-IDF trước, chỉ gọi LLM cho 32% issue mà điểm gần như bằng LLM, nên rẻ hơn khoảng 3 lần.” |
| 1:35–2:00 | Mở `reports/error_analysis.md`, cuộn tới phần nhận xét. Chỉ một ca như `st.metric` (#12308). | “Confidence do LLM tự khai không dùng được: ca sai vẫn báo 0.9. Nhiều lỗi nằm giữa hai nhóm, cả hai mô hình cùng sai. Có vài ca LLM làm trái danh sách lệnh trong prompt. Model lớn hơn có thể sửa được nhưng mình chưa đo, vì không chấm test lần hai.” |
| 2:00–2:25 | Mở workflow n8n, chỉ node GitHub GET, node gọi predictor, rồi mở `reports/shadow_mode.md`. | “n8n định kỳ đọc issue mới, chỉ dùng GET, không bao giờ ghi lên GitHub. Predictor lưu dự đoán vào Postgres để sau này so với nhãn người gắn. Hiện có 10 dự đoán, chưa issue nào có nhãn người, nên độ khớp trên issue mới là chưa đo.” |
| 2:25–2:45 | Chạy lệnh kiểm thử bên dưới. Quay mục Measured vs. not measured. | “Test chạy offline, kiểm tra số trong README khớp với file nguồn. Mình ghi rõ cái gì đã đo, cái gì chưa, ví dụ tác động lên khối lượng việc của maintainer là chưa đo.” |

```sh
uv run python src/make_readme_tables.py
uv run pytest tests -q -p no:cacheprovider
```
