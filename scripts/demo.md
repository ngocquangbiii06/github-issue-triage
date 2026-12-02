# Kịch bản demo GitHub Issue Triage

Thời lượng khoảng 3 phút. Mở sẵn README đã render, Swagger UI của predictor (`http://127.0.0.1:8020/docs`), terminal tại thư mục gốc và workflow n8n (`http://localhost:5678`). Giữ màn hình cấu hình và thông tin xác thực ngoài khung hình. Mọi con số dưới đây đã đo; con số nào chưa đo hoặc cỡ mẫu nhỏ đều nói rõ.

| Thời gian | Màn hình và thao tác | Lời thoại |
| --- | --- | --- |
| 0:00–0:20 | Mở đầu README và sơ đồ kiến trúc. | “Dự án này định tuyến issue thật của Streamlit vào 7 nhóm thành phần và gắn cờ issue gửi nhầm form. Mình so một mô hình TF-IDF rẻ với một LLM chạy free tier trên Groq.” |
| 0:20–0:50 | Cuộn đến Finding 1 và Finding 2. Chỉ dòng “Use the form label” 0.859 và cột Misfiled caught 0/8. | “Lúc đầu mình định đoán bug hay feature, nhưng form của Streamlit tự gắn nhãn loại. Chép nhãn form đã được 0.859, nên bài toán đó bị lộ nhãn. Streamlit còn có bot AI tự gắn nhãn, nên mình đọc lịch sử event và chỉ lấy nhãn do người gắn làm ground truth.” |
| 0:50–1:30 | Đến Results. Chỉ bảng component (TF-IDF 0.771, LLM 0.867), rồi bảng ý nghĩa thống kê và đoạn Hybrid routing. | “Chia theo thời gian: issue cũ dùng để chỉnh prompt, 257 issue mới chỉ chấm đúng một lần, cấu hình khoá trước. LLM hơn TF-IDF khoảng 10 điểm macro-F1, khoảng tin cậy không chứa 0. Bản lai chạy TF-IDF trước, chỉ gọi LLM cho 32% issue mà điểm gần như bằng LLM, nên rẻ hơn khoảng 3 lần.” |
| 1:30–1:55 | Mở `reports/error_analysis.md`, cuộn tới phần nhận xét. Chỉ một ca như `st.metric` (#12308). | “Confidence do LLM tự khai không dùng được: ca sai vẫn báo 0.9. Nhiều lỗi nằm giữa hai nhóm, cả hai mô hình cùng sai. Có vài ca LLM làm trái danh sách lệnh trong prompt. Model lớn hơn có thể sửa được nhưng mình chưa đo, vì không chấm test lần hai.” |
| 1:55–2:20 | Mở `http://127.0.0.1:8020/docs` (hoặc chạy `POST /predict` từ terminal), chọn một trong 3 ví dụ dựng sẵn từ dropdown Examples (`bug_tfidf`, `ambiguous_hybrid`, `llm_all_or_fallback`) và bấm Execute. | “Người review có thể chạy API ngay không cần key LLM: `ensure_tfidf_model.py` tự build `models/tfidf_serving.joblib` từ tập parquet trong repo. Endpoint `POST /predict` hoàn toàn stateless nên không làm bẩn dữ liệu shadow, trả về đầy đủ nhánh định tuyến, xác suất TF-IDF, độ trễ và tự fallback sang TF-IDF (`tfidf_fallback`) nếu thiếu `GROQ_API_KEY` hoặc hết quota.” |
| 2:20–2:45 | Mở workflow n8n, chỉ 3 node GitHub `GET`, node gọi predictor, rồi mở `reports/shadow_mode.md`. | “n8n định kỳ đọc issue mới, chỉ dùng GET, không bao giờ ghi lên GitHub. Predictor lưu dự đoán vào Postgres để sau này đối chiếu với nhãn người gắn. Hiện có 10 dự đoán (7 TF-IDF, 3 LLM) qua 31 lượt chạy và đã kiểm tra ground truth cho cả 10 issue: 4 issue chấm được component đạt `final_component` agreement 75,0% (n=4; đề xuất thô LLM 100,0%, n=1), và 3 issue chấm được misfiled đạt 100,0% (n=3). Cỡ mẫu n=1..4 còn rất nhỏ, chưa đủ kết luận thống kê và cần chạy dài hơn.” |
| 2:45–3:05 | Chạy lệnh kiểm thử bên dưới. Quay mục Measured vs. not measured. | “Test chạy offline, kiểm tra số trong README khớp với file nguồn và workflow chỉ dùng GET. Mình ghi rõ cái gì đã đo, cái gì còn quá ít mẫu, và cái gì chưa đo — ví dụ tác động lên khối lượng việc của maintainer vẫn chưa đo.” |

Kiểm tra nhanh API trực tiếp (trên PowerShell):

```powershell
Invoke-RestMethod http://127.0.0.1:8020/health
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8020/predict -ContentType "application/json" -Body '{"title":"st.dataframe column_config.NumberColumn ignores format string","body":"### Summary\nUsing st.column_config.NumberColumn in st.dataframe renders unformatted floats.","policy":"hybrid"}'
```

Kiểm thử offline và đồng bộ bảng README:

```sh
uv run python src/make_readme_tables.py
uv run pytest tests -q -p no:cacheprovider
```
