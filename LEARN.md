# LEARN — câu hỏi phỏng vấn để ôn

Mỗi phần xong thì thêm 3–5 câu. Trả lời ngắn, nói được trong 30 giây.

## Phần 1 — Lấy dữ liệu từ GitHub API

**1. Endpoint `/issues` của GitHub trả cả Pull Request. Em lọc thế nào?**
Mỗi item là PR sẽ có key `pull_request`. Em bỏ các item đó. Lần lấy 1.000 issue phải bỏ 6.370 PR, vì Streamlit có rất nhiều PR.

**2. Em xử lý phân trang ra sao?**
Dùng `per_page=100` và đọc header `Link` (`rel="next"`) để lấy URL trang kế. Không tự cộng số trang, vì Link header là cách GitHub khuyến nghị và không bị lệch khi dữ liệu thay đổi.

**3. Rate limit xử lý thế nào?**
Hai loại: primary (5.000 request/giờ, header `X-RateLimit-Remaining` = 0 → chờ tới `X-RateLimit-Reset`) và secondary (403/429 có `Retry-After` → chờ đúng số giây đó). Lỗi 5xx/mạng thì retry exponential backoff. Gần hết quota thì chủ động chậm lại.

**4. Sao phải lấy cả "events" của issue?**
Nhãn trên issue chỉ cho biết trạng thái cuối. Events cho biết **ai** gắn nhãn và **lúc nào**. Nhờ vậy em phát hiện nhãn type do template tự gắn ngay lúc tạo issue, không phải maintainer gắn.

## Phần 2 — EDA, leakage, chia dữ liệu

**1. Phát hiện quan trọng nhất trong EDA là gì?**
Nhãn `type:bug`/`type:enhancement` do form issue tự gắn. 918/1.000 nhãn được gắn lúc tạo issue bởi chính người báo; nhãn form đúng với nhãn cuối 95,2%. Nên phân loại bug/enhancement gần như vô ích: tin luôn nhãn form đã được macro-F1 0,859 trên test. Em đổi bài toán sang `area:*` do maintainer gắn tay.

**2. Leakage ở đây là gì, em chứng minh thế nào?**
Body issue chứa heading riêng của từng form (`### Steps To Reproduce` chỉ có ở form bug). Model đọc body đầy đủ học heading thay vì nội dung. Em so 2 bản text: đầy đủ có CV macro-F1 0,945 trên dev, còn bản chỉ title + Summary là 0,857. Chênh lệch đó là phần "ăn gian" từ cấu trúc form.

**3. Sao chia dev/test theo thời gian mà không chia ngẫu nhiên?**
Trong thực tế model dự đoán issue **tương lai**. Chia ngẫu nhiên làm issue của cùng giai đoạn (cùng tính năng mới, cùng bug) nằm ở cả train lẫn test → điểm ảo cao. Em lấy 80% issue cũ nhất làm dev, 20% mới nhất làm test.

**4. Dữ liệu của em có bias gì?**
Chỉ lấy issue **đã đóng** → feature request mới thường còn mở nên bị thiếu ở giai đoạn gần đây (test có 23% enhancement, dev có 35%). Đây là survivorship bias; em ghi trong phần hạn chế.

## Phần 3 — Baseline TF-IDF + Logistic Regression

**1. Sao dùng baseline đơn giản trước LLM?**
Để có mốc so sánh rẻ, nhanh, giải thích được. Nếu LLM không vượt baseline rõ ràng thì không đáng tốn chi phí và độ trễ. Ở đây em còn thêm 2 baseline "ngu": luôn đoán lớp đông (0,435) và tin nhãn form (0,859).

**2. Sao dùng macro-F1 mà không dùng accuracy?**
Dữ liệu lệch (test 144 bug / 43 enhancement). Luôn đoán bug đã được accuracy 77% nhưng macro-F1 chỉ 0,435. Macro-F1 lấy trung bình F1 từng lớp nên lớp hiếm được tính ngang lớp đông.

**3. Em chọn hyperparameter thế nào mà không "nhìn" test?**
Grid search C ∈ {0.3, 1, 3, 10} bằng 5-fold CV chỉ trên dev, fit lại trên toàn dev, rồi chấm test một lần với cấu hình cố định.

**4. Kết quả "issue gửi nhầm form" nói lên điều gì?**
Trong test có 8 issue bị maintainer đổi nhãn so với form. Tin nhãn form bắt được 0/8, TF-IDF đọc text đầy đủ cũng 0/8 (vì nó học heading của form), TF-IDF trên text sạch bắt được 3/8. Số mẫu quá ít để kết luận, nhưng gợi ý bài toán phụ có giá trị: phát hiện issue gửi nhầm form.

**5. `class_weight="balanced"` làm gì?**
Tăng trọng số lỗi ở lớp hiếm tỉ lệ nghịch với tần suất, để model không chỉ đoán lớp đông.
