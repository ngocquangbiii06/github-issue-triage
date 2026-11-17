# Label counts — streamlit/streamlit

- Tổng issue: **3000**
- Khoảng thời gian tạo: 2022-03-10T14:53:58Z → 2026-11-14T16:06:51Z
- 80% cũ nhất: 2400; 20% mới nhất: 600.
- Sắp theo created_at tăng dần, hòa thì theo number; nhóm cũ lấy floor(0.8 × N).
- Bảng nhãn đếm nhãn hiện tại, mỗi nhãn tối đa một lần trên mỗi issue.

## area:*

- Issue có ≥1 nhãn area: 483/3000
- Issue có ≥2 nhãn area: 85/3000
- Độ phủ tính trên toàn bộ nhãn của nhóm, kể cả ngoài top 15.

| Nhãn | Tổng issue | 80% cũ nhất | 20% mới nhất |
|---|---:|---:|---:|
| area:frontend | 79 | 23 | 56 |
| area:widgets | 51 | 35 | 16 |
| area:styling | 47 | 36 | 11 |
| area:layout | 43 | 23 | 20 |
| area:server | 43 | 19 | 24 |
| area:dependencies | 38 | 27 | 11 |
| area:deployment | 30 | 23 | 7 |
| area:accessibility | 21 | 6 | 15 |
| area:performance | 21 | 15 | 6 |
| area:windows | 21 | 14 | 7 |
| area:security | 19 | 11 | 8 |
| area:arrow | 18 | 11 | 7 |
| area:backend | 18 | 6 | 12 |
| area:mobile | 16 | 10 | 6 |
| area:contribution | 15 | 8 | 7 |
| area:threading/processing | 13 | 11 | 2 |
| area:elements | 12 | 11 | 1 |
| area:events | 12 | 9 | 3 |
| area:execution-model | 10 | 1 | 9 |
| area:utilities | 10 | 9 | 1 |
| area:network | 8 | 4 | 4 |
| area:integrations | 7 | 2 | 5 |
| area:debugging | 4 | 2 | 2 |
| area:localization | 4 | 2 | 2 |
| area:typing | 4 | 0 | 4 |
| area:docker | 3 | 2 | 1 |
| area:onboarding | 3 | 3 | 0 |
| area:protobuf | 3 | 3 | 0 |
| area:ai | 2 | 0 | 2 |
| area:printing | 2 | 2 | 0 |

### Ai gắn nhãn?

Đếm sự kiện labeled (kể cả nhãn đã bị gỡ), không đếm unlabeled. bot: login chứa 'bot' (không phân biệt hoa/thường, ưu tiên trước author); author: actor là tác giả issue; other: người còn lại (kể cả actor không còn thông tin). other không xác nhận quyền maintainer.

| Nhóm | Số lần gắn nhãn |
|---|---:|
| author | 46 |
| bot | 177 |
| other | 328 |

## feature:* (top 15)

- Issue có ≥1 nhãn feature: 1779/3000
- Issue có ≥2 nhãn feature: 424/3000
- Độ phủ tính trên toàn bộ nhãn của nhóm, kể cả ngoài top 15.

| Nhãn | Tổng issue | 80% cũ nhất | 20% mới nhất |
|---|---:|---:|---:|
| feature:st.dataframe | 162 | 129 | 33 |
| feature:st.data_editor | 114 | 93 | 21 |
| feature:multipage-apps | 76 | 67 | 9 |
| feature:cache | 70 | 60 | 10 |
| feature:community-cloud | 68 | 58 | 10 |
| feature:custom-components | 60 | 39 | 21 |
| feature:markdown | 59 | 44 | 15 |
| feature:st.selectbox | 57 | 38 | 19 |
| feature:st.column_config | 54 | 43 | 11 |
| feature:st.file_uploader | 54 | 40 | 14 |
| feature:st.multiselect | 51 | 36 | 15 |
| feature:st.altair_chart | 50 | 41 | 9 |
| feature:st.date_input | 49 | 32 | 17 |
| feature:st.plotly_chart | 49 | 44 | 5 |
| feature:config | 47 | 35 | 12 |

### Ai gắn nhãn?

Đếm sự kiện labeled (kể cả nhãn đã bị gỡ), không đếm unlabeled. bot: login chứa 'bot' (không phân biệt hoa/thường, ưu tiên trước author); author: actor là tác giả issue; other: người còn lại (kể cả actor không còn thông tin). other không xác nhận quyền maintainer.

| Nhóm | Số lần gắn nhãn |
|---|---:|
| author | 264 |
| bot | 271 |
| other | 1625 |
