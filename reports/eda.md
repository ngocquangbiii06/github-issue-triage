# EDA — streamlit/streamlit closed issues

- Số issue: **1000** (đã đóng, không tính PR)
- Khoảng thời gian tạo: 2024-11-24 → 2026-11-14
- Chia theo thời gian: dev = 800 issue tạo trước 2026-04-10 09:43, test = 200 issue mới nhất
- Thời gian từ lúc tạo đến lúc đóng: median 4.5 ngày, p90 260.8 ngày

## Lý do đóng
| state_reason   |   n |
|:---------------|----:|
| completed      | 873 |
| duplicate      |  64 |
| not_planned    |  63 |

## Nhãn mục tiêu (type cuối cùng) theo split
`None` = không có type:bug/enhancement, hoặc có cả hai → loại khỏi bài toán phân loại type.
| split   |   None |   bug |   enhancement |   All |
|:--------|-------:|------:|--------------:|------:|
| dev     |     43 |   489 |           268 |   800 |
| test    |     13 |   144 |            43 |   200 |
| All     |     56 |   633 |           311 |  1000 |

## Leakage: nhãn type đến từ đâu?
Template `bug_report.yml` tự gắn `type:bug`, `feature_request.yml` tự gắn `type:enhancement`. `template_label` = nhãn type có mặt trong 120 giây đầu sau khi tạo issue.
| template_label   |   None |   bug |   enhancement |   All |
|:-----------------|-------:|------:|--------------:|------:|
| None             |     23 |    38 |            15 |    76 |
| bug              |     31 |   593 |            41 |   665 |
| enhancement      |      2 |     2 |           255 |   259 |
| All              |     56 |   633 |           311 |  1000 |

- Trong 891 issue có cả nhãn ban đầu và nhãn cuối, nhãn template **đúng 95.2%** → chỉ 4.8% bị maintainer sửa.
- Body issue chứa heading riêng của từng form (`### Steps To Reproduce` vs `### Why?`):
| form         |   None |   bug |   enhancement |
|:-------------|-------:|------:|--------------:|
| bug_form     |     32 |   606 |            43 |
| feature_form |      3 |     2 |           245 |
| other        |     21 |    25 |            23 |

⇒ Một model đọc nguyên body chỉ cần học heading là đạt điểm cao. Baseline dùng `text_clean` (title + mục Summary) để đo khả năng hiểu nội dung thật.

## Nhãn maintainer gắn (ứng viên cho bài toán khó hơn)
- `priority:*`: 5 nhãn khác nhau, phủ 360/1000 issue. Top: priority:P3 (184), priority:P2 (113), priority:P1 (33), priority:P4 (28), priority:P0 (2)
- `area:*`: 28 nhãn khác nhau, phủ 236/1000 issue. Top: area:frontend (59), area:server (29), area:layout (25), area:widgets (21), area:styling (15), area:accessibility (15), area:contribution (14), area:dependencies (14)
- `feature:*`: 110 nhãn khác nhau, phủ 697/1000 issue. Top: feature:st.dataframe (57), feature:st.data_editor (32), feature:theming (31), feature:authentication (30), feature:st.fragment (28), feature:st.selectbox (27), feature:markdown (26), feature:custom-components (25)

## Độ dài text
- `text_full`: median 1584 ký tự, p90 3524
- `text_clean`: median 408 ký tự, p90 1023

![issues per month](figures/issues_per_month.png)

## Lưu ý / hạn chế dữ liệu
- Chỉ lấy issue **đã đóng** → issue mới mà còn mở (thường là feature request) bị thiếu ở giai đoạn gần đây. Đây là lý do tỉ lệ enhancement trong test thấp hơn dev.
- Nhãn cuối cùng có thể vẫn sai/thiếu; ta coi nó là ground truth tốt nhất có được.