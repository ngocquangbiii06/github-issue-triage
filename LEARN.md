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

## Task 01 — Fetch có cache và báo cáo nhãn

**1. Làm sao tránh hỏng snapshot khi chương trình bị ngắt?**
Ghi toàn bộ nội dung vào file tạm trong cùng thư mục, flush/fsync rồi dùng `os.replace`. File đích chỉ được thay khi file tạm đã ghi xong. Mỗi file được thay nguyên tử riêng, không phải một transaction chung cho snapshot và metadata.

**2. Chạy lại tiết kiệm API ở đâu?**
Events đã có file cache thì đọc local, kể cả cache rỗng. Events mới chỉ được ghi cache sau khi lấy đủ các trang. Danh sách issue vẫn được lấy lại để có các issue đóng mới nhất; metadata đếm số trang và PR thực sự đã duyệt của lần chạy đó.

**3. Số issue có nhãn khác số lần gắn nhãn thế nào?**
Độ phủ dùng nhãn hiện tại, mỗi nhãn đếm tối đa một lần trên mỗi issue. Người gắn nhãn được đếm qua từng event `labeled`, kể cả nhãn sau đó bị gỡ; event `unlabeled` không làm tăng số lần gắn.

**4. Báo cáo chia thời gian và nhận diện bot ra sao?**
Sắp issue theo `created_at`, hòa thì theo `number`; lấy floor(0.8 × N) issue cũ nhất. Actor có login chứa `bot` được xếp nhóm bot trước, rồi mới so với tác giả; actor còn lại hoặc thiếu thông tin vào other. Nhóm other không chứng minh actor có quyền maintainer.

**5. Test API offline kiểm tra được gì?**
Mock response ở biên HTTP để chạy logic thật về Link header, lọc PR, dừng đủ N, rate limit và cache. Mock `time.sleep` để xác nhận khoảng chờ mà không chờ thật. Fixture filesystem kiểm tra metadata và báo cáo; chặn `requests.Session.request` để test không vô tình gọi mạng.

## Task 03 — LLM classifier

**1. Vì sao dùng strict JSON schema mà vẫn validate ở client?**
Schema phía API giúp ép cấu trúc, còn client kiểm tra lại nhãn hợp lệ, field bắt buộc, confidence và độ dài reason. Model hoặc response lỗi vẫn có thể không tuân theo hợp đồng; dữ liệu sai phải retry rồi chuyển người duyệt.

**2. Vì sao AREAS và mô tả phải nằm trong config?**
Danh sách area chưa chốt nên prompt và schema cùng đọc một nguồn. Hash tính trên prompt đã chèn danh sách, mô tả và schema; đổi taxonomy sẽ không dùng nhầm cache của prompt cũ.

**3. Em xử lý 429 và hết quota ngày thế nào?**
Đọc Retry-After dạng số giây hoặc HTTP date. Nếu lớn hơn 120 giây thì ném QuotaExhausted để dừng lượt chạy; thiếu header thì dùng exponential backoff kèm jitter, giới hạn số lần retry.

**4. Cache giúp tiết kiệm quota nhưng cần tránh lỗi gì?**
Khóa gồm issue number, prompt hash và model; kiểm tra thêm hash nội dung để phát hiện issue đã sửa. Chỉ cache dự đoán hợp lệ, ghi nguyên tử; cache hỏng thì gọi lại. Cache hit không phát sinh token mới.

**5. Khi nào cần người duyệt, và phát hiện gửi nhầm form ra sao?**
Confidence dưới ngưỡng hoặc status error thì needs_human=True. So form_type_guess với template_label hoặc form gốc để suy ra is_misfiled; thiếu thông tin form thì trả None, không đoán là đúng hay sai.

## Task 02 — Dataset component và các baseline

**1. Vì sao lọc nhãn do bot gắn?**
Bot của Streamlit có thể gắn nhãn theo gợi ý của LLM. Dùng những nhãn đó làm đáp án sẽ đo mức độ bắt chước LLM. Em kiểm tra event `labeled` cuối của nhãn hiện tại và thống kê riêng các nhãn chưa rõ nguồn gốc.

**2. Vì sao định nghĩa taxonomy trước khi huấn luyện?**
Chốt nhóm theo tên nhãn giúp giữ tiêu chí đánh giá ổn định. Nếu đổi nhóm sau khi xem điểm, điểm có thể tăng chỉ vì cách gộp lớp thuận lợi hơn.

**3. Vì sao loại `multi` khỏi baseline component?**
Mỗi dự đoán chỉ có một nhãn, trong khi issue `multi` có nhiều nhóm hợp lệ. Em vẫn đếm các issue này theo split để thấy phạm vi đánh giá.

**4. Em chọn ngưỡng báo gửi nhầm form thế nào?**
Trên dev, em dùng xác suất lớp đối diện với nhãn form từ dự đoán ngoài fold rồi chọn ngưỡng có F1 cao nhất. Em giữ cố định ngưỡng đó khi chấm test.

## Task 04 — Đánh giá LLM (dev/test, lock, chi phí)

1. **Vì sao chỉnh prompt trên dev và chỉ chấm test sau khi đã chốt cấu hình?** Mỗi kết quả dùng để chọn prompt đều ảnh hưởng đến lựa chọn. Giữ tập test theo thời gian đến cuối giúp đo khả năng tổng quát hóa cho issue mới. Giữ seed và phân tầng theo component giúp so sánh các phiên bản prompt trên cùng mẫu dev.
2. **Khóa test và cache đảm nhận việc gì khi hết quota?** Khóa ghi hash của prompt đã render, model và trạng thái hoàn tất. Lần chạy lại phải khớp cấu hình và tiếp tục từ phần đã lưu, còn cache giúp dùng lại dự đoán hợp lệ mà không gọi lại Groq.
3. **Vì sao báo cáo cả macro-F1 toàn tập, macro-F1 phần tự tin và coverage?** Macro-F1 toàn tập cho thấy chất lượng theo từng nhóm với trọng số bằng nhau. Macro-F1 phần tự tin cho biết chất lượng khi hệ thống tự xử lý, còn coverage cho biết tỷ lệ issue được xử lý theo cách đó. Tăng ngưỡng tự tin có thể chuyển thêm issue sang người kiểm duyệt.
4. **Đo độ trễ và chi phí API thế nào khi có retry, cache và free tier?** Tính p50/p95 từ các lượt HTTP ghi nhận và cộng token cả lượt retry có usage. Cache hit không phát sinh lượt gọi. Báo cáo số tiền thực trả trên free tier và ước tính riêng theo giá input/output khi có đơn giá.
5. **So sánh F1 misfiled giữa TF-IDF và LLM cần kiểm tra gì?** Đối chiếu điều kiện chọn tập đánh giá và số dương thật. Baseline dùng các issue test có nhãn misfiled, còn LLM chỉ dùng các issue đủ nhãn trong tập đánh giá component.

## Task 05a — Shadow mode: hạ tầng

1. **Shadow mode dùng để làm gì?** Hệ thống dự đoán trên issue mới và lưu kết quả để đối chiếu về sau với nhãn người gắn. Quy trình triage của maintainers vẫn diễn ra bình thường.
2. **Workflow bảo đảm chỉ đọc GitHub như thế nào?** Ba request gửi tới GitHub đều dùng `GET` với credential chỉ đọc. Các request `POST` gửi dữ liệu tới predictor nội bộ.
3. **Chạy lại cùng một issue được xử lý thế nào?** Khóa chính gồm số issue, model và phiên bản prompt. Upsert cập nhật hàng theo khóa đó, còn `has_ok_prediction()` giúp bỏ qua công việc đã thành công.
4. **Điều gì xảy ra khi hết quota?** Lưu trạng thái `skipped_quota` và số lượt bỏ qua trong nhật ký lượt chạy. Lượt sau có thể thử lại các khóa chưa có kết quả `ok` nếu issue còn trong đợt lấy dữ liệu.
5. **Vì sao đọc lịch sử sự kiện nhãn?** Danh sách nhãn hiện tại cho biết nhãn còn trên issue. Sự kiện gắn và gỡ nhãn có thông tin tác nhân để predictor xác định nguồn gốc của nhãn.

## Task 05b — Predictor API

1. **Vì sao khóa dự đoán gồm số issue, model và phiên bản prompt?** Cùng một issue có thể được dự đoán với nhiều cấu hình. Mỗi cấu hình có một bản ghi riêng. Predictor bỏ qua cấu hình đã có kết quả `ok` và thử lại khi trạng thái là `error` hoặc `skipped_quota`.
2. **Điều gì xảy ra khi hết quota giữa lượt chạy?** Predictor lưu `skipped_quota` cho issue đang xử lý và các issue đủ điều kiện còn lại trong payload. Khi workflow gửi lại chúng, predictor tiếp tục từ các issue chưa có kết quả `ok`.
3. **Vì sao cần lịch sử sự kiện khi tính ground truth?** Nhãn hiện tại cho biết kết quả triage. Tác nhân của sự kiện gắn nhãn gần nhất cho biết có cần loại nhãn do bot gắn hay không. Quy tắc trùng với bước dựng dataset.
4. **Nhãn form được xác định thế nào?** Khi dự đoán, predictor dùng nhãn type hiện tại làm đại diện cho nhãn form. Nếu issue đã được triage, nhãn đó có thể đã đổi. Khi tính ground truth, predictor tìm nhãn type từ sự kiện trong cửa sổ lúc tạo issue.
5. **Mẫu số của agreement là gì?** Mỗi chỉ số chỉ đếm hàng dự đoán `ok` có cả dự đoán và ground truth hợp lệ cho chỉ số đó. Ví dụ, một issue có thể dùng để đo agreement component dù chưa xác định được misfiled.

## Task 06a — README tự sinh số liệu

1. **Vì sao điểm macro-F1 cao chưa đủ để đánh giá mô hình phân loại loại issue?** Heading và nhãn do form tự thêm có thể tiết lộ lựa chọn của người gửi. Đối chiếu mô hình chỉ đọc title và summary, rồi xem mô hình phát hiện được bao nhiêu ca gửi nhầm form.
2. **Vì sao dự án truy nguồn người gắn nhãn?** Một số nhãn cuối là đầu ra từ AI triage của Streamlit. Event `labeled` cuối cho biết ai gắn nhãn đang có hiệu lực, để tập đánh giá giữ nhãn do người gắn.
3. **Làm sao để số trong README khớp với report?** Script đọc file nguồn và cập nhật từng khối Markdown theo marker. Test chạy trên fixture để kiểm tra định dạng số, phần văn bản bao quanh và kết quả khi sinh lại.
4. **Khi nào có thể so sánh F1 của hai mô hình phát hiện nhầm form?** Cần biết hai mô hình được chấm trên cùng mẫu và cùng định nghĩa nhãn dương. Số mẫu dương giúp giải thích mức độ biến động của điểm khi tập test có ít ca nhầm form.
5. **Shadow mode đo được gì?** Quy trình ghi dự đoán cho issue mới rồi đối chiếu với nhãn do người gắn khi nhãn có sẵn. Độ đồng thuận đo được giới hạn ở các issue có ground truth. Thời gian thực tế tiết kiệm cho maintainer cần một phép đo riêng.

## Task 07 — Kết hợp TF-IDF + LLM

1. **Vì sao dùng xác suất out-of-fold để chọn ngưỡng trên dev?**

   Mỗi issue được dự đoán bởi pipeline chỉ fit TF-IDF và logistic regression trên các fold còn lại. Xác suất trên dữ liệu mô hình đã fit có thể quá cao và làm sai lệch ngưỡng.

2. **Vì sao dùng bất đồng giữa TF-IDF và LLM để chuyển người duyệt?**

   Hai mô hình dựa trên các tín hiệu khác nhau, nên bất đồng là lý do để kiểm tra thêm. Chúng vẫn có thể đồng ý cùng một nhãn sai, vì vậy cần đo cả độ phủ lẫn chất lượng trên các issue được tự động xử lý.

3. **Chọn ngưỡng thế nào và khi nào được dùng nhãn test?**

   Tìm ngưỡng có macro-F1 tự động cao nhất trong các ngưỡng đạt độ phủ tối thiểu trên dev. Sau khi chốt ngưỡng, áp dụng nguyên giá trị đó lên test và dùng nhãn test để tính điểm.

4. **Macro-F1 toàn tập xử lý `needs_human` ra sao?**

   Issue chuyển người duyệt đóng góp một false negative cho lớp thật và vẫn nằm trong mẫu số của coverage. Macro-F1 tự động chỉ tính trên các issue hệ thống đã gán nhãn, nên cần đọc cùng macro-F1 toàn tập.

5. **Đổi seed dev giúp kiểm tra điều gì?**

   Đổi seed tạo một mẫu phân tầng khác để xem chất lượng prompt hoặc chính sách có ổn định giữa các mẫu dev hay không. Giữ seed giúp tái lập mẫu khi so sánh các lần chạy.

## Task 08 — Hình minh hoạ

1. **Vì sao heatmap chuẩn hóa theo hàng nhưng vẫn ghi số đếm trong ô?**

   Mỗi hàng tương ứng với một lớp thật. Màu thể hiện tỷ lệ dự đoán trong lớp đó để so sánh các lớp có quy mô khác nhau. Số đếm cho biết có bao nhiêu mẫu đứng sau mỗi tỷ lệ.
2. **Vì sao giữ `multi` trong biểu đồ phân bố nhưng loại khỏi confusion matrix?**

   Biểu đồ phân bố cho thấy quy mô của các issue thuộc nhiều component. Confusion matrix chấm mô hình phân loại đơn nhãn nên chỉ lấy các issue có đúng một component.
3. **Vì sao ghi seed và cỡ mẫu cho mỗi lần thử prompt trên dev?**

   Macro-F1 có thể thay đổi khi đổi mẫu dev. Seed và cỡ mẫu giúp nhận ra các lượt có cùng cách lấy mẫu. Đường TF-IDF là mốc cross-validation trên dev, còn mỗi cột LLM đo trên một mẫu dev cụ thể.

## Task 05c — Shadow mode lai TF-IDF → LLM

**1. Em chọn ngưỡng định tuyến TF-IDF sang LLM như thế nào?**

Em so sánh các ngưỡng trên tập dev, rồi cố định ngưỡng đã chọn trước khi đánh giá trên test. Khi xác suất cao nhất của TF-IDF đạt ngưỡng, em dùng dự đoán TF-IDF. Các trường hợp dưới ngưỡng được chuyển sang LLM.

**2. Em xử lý hết quota LLM giữa một lượt chạy như thế nào?**

Em dùng kết quả TF-IDF đã tính cho issue đó và cho những issue cần LLM còn lại trong lượt. Em lưu route `tfidf_quota_fallback` và đếm số lần dùng nó để theo dõi ảnh hưởng của quota.

**3. Em đo agreement cho chính sách lai như thế nào khi chỉ một số issue có nhãn người gắn?**

Em so sánh `final_component` với nhãn người gắn trên các bản ghi dự đoán thành công có component hợp lệ ở cả hai phía. Em công bố cả tỷ lệ trùng nhãn và mẫu số `n` để người đọc biết phép đo dựa trên bao nhiêu bản ghi.

## Task 09 — Sửa lỗi sau code review

**1. Vì sao không được chọn lại ngưỡng ensemble khi đã có kết quả test, mà phải đọc từ `frozen_test_config.json`?**
Nếu chạy lại bước chọn ngưỡng trên dev sau khi đã thấy test, hoặc để `--min-coverage` thay đổi theo kết quả test, ngưỡng sẽ bị điều chỉnh gián tiếp theo tập test (rò rỉ thông tin). Đọc policy chính và ngưỡng từ `frozen_test_config.json` đảm bảo tiêu chí chấm test được chốt cố định trước khi đánh giá.

**2. Vì sao cần kiểm tra SHA-256 của dữ liệu, model, prompt, `llm_test_lock.json` và tính lại metric từ CSV trong `compare.py` / `error_analysis.py`?**
Các file JSON tổng hợp và CSV dự đoán được ghi tách nhau; nếu thay một CSV dự đoán hoặc chỉnh lại dữ liệu/model/prompt giữa các lần chạy mà chỉ kiểm tra số dòng hoặc danh sách `number`, báo cáo vẫn chạy nhưng kết hợp số liệu từ hai cấu hình khác nhau. Kiểm tra SHA-256 theo `frozen_test_config.json` và đối chiếu metric tính lại từ CSV (sai lệch tối đa `1e-9`) giúp phát hiện lệch nguồn ngay trước khi xuất Markdown.

**3. Phân tích độ nhạy theo nguồn nhãn (sensitivity analysis) kiểm tra điều gì?**
Quy tắc mặc định giữ lại các nhãn `feature:*` có `actor` bị thiếu (`None`) vì không chứng minh được là bot. Tuy nhiên nhãn thiếu actor có thể là nhãn chưa rõ nguồn; sensitivity analysis chấm lại TF-IDF và LLM trên tập con test mà mọi nhãn `feature:*` hiện tại đều có event `labeled` cuối từ một actor xác nhận không phải bot, giúp kiểm tra xem kết quả mô hình có bị phụ thuộc vào các ca mơ hồ này không.

**4. Trong shadow mode, `config_hash` và việc thống nhất `needs_human` giải quyết vấn đề gì?**
Trước đây khóa dự đoán chỉ gồm `(issue_number, model, prompt_version)` nên đổi nội dung file prompt, policy, ngưỡng TF-IDF hay model TF-IDF vẫn tái sử dụng hàng `ok` cũ và trộn lẫn kết quả giữa các cấu hình; thêm `config_hash` vào bảng `predictions` và `has_ok_prediction` giúp tự động chạy lại khi cấu hình thay đổi. Đồng thời, thống nhất `needs_human=True` thành bỏ trống `final_component` (chỉ giữ đề xuất thô ở `component_pred`) và tách metric `raw` trong ensemble giúp định nghĩa coverage nhất quán giữa offline và shadow mode.

## Kết quả test cuối (2026-11-19)

**1. LLM hơn TF-IDF 0,096 macro-F1 trên 257 issue — làm sao biết không phải do may?**
Em dùng bootstrap ghép cặp: lấy mẫu lại cùng một tập issue cho cả hai mô hình 10.000 lần, tính hiệu macro-F1 mỗi lần → khoảng tin cậy 95% là [+0,033; +0,163], không chứa 0. Thêm kiểm định McNemar trên từng issue: 34 ca chỉ LLM đúng, 13 ca chỉ TF-IDF đúng, p = 0,003. Ghép cặp quan trọng vì hai mô hình chấm trên cùng issue, nên phương sai của hiệu nhỏ hơn so với so hai khoảng tin cậy riêng.

**2. Vì sao không dùng confidence do LLM tự trả về để chuyển ca khó cho người?**
Em đã đo: cả 257 dự đoán đều có confidence ≥ 0,6, ca sai vẫn có trung vị 0,9, nên ngưỡng 0,6 không bao giờ kích hoạt. Điểm tự khai của LLM không được hiệu chỉnh. Em định tuyến bằng xác suất của TF-IDF (đã kiểm trên dev) hoặc bằng việc hai mô hình đồng ý với nhau.

**3. Nếu chỉ được trả tiền cho ít lần gọi LLM, em chọn gì?**
Chính sách lai: TF-IDF trước, chỉ gọi LLM khi xác suất TF-IDF < 0,5 (ngưỡng chọn trên dev, khoá trước test). Trên test nó gọi LLM cho 31,9% issue, macro-F1 0,865 so với 0,867 của LLM gọi mọi issue; hiệu +0,002, CI [−0,041; +0,047] → không phân biệt được. Chi phí và độ trễ giảm khoảng 3 lần.

**4. Lỗi còn lại của LLM là gì, và em sẽ sửa thế nào?**
15/28 ca LLM sai thì TF-IDF cũng sai: chủ yếu là issue nằm giữa hai nhóm (crash nằm giữa runtime và platform, phần tử nằm trong container). Đây là giới hạn của taxonomy và nhãn hơn là của mô hình. Khoảng 6 ca LLM làm trái danh sách lệnh ngay trong prompt (ví dụ `st.metric`) → thử model lớn hơn hoặc reasoning cao hơn, nhưng phải đánh giá trên dữ liệu mới (shadow mode), vì tập test đã dùng một lần.

**5. Em trình bày cái chưa đo thế nào?**
README có bảng "Measured vs. not measured". Ví dụ shadow mode mới có 10 dự đoán, chưa issue nào có nhãn người, nên độ khớp trên issue mới ghi là chưa đo; tác động lên khối lượng việc của maintainer cũng chưa đo.
