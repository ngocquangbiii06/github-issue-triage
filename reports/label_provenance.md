# Nguồn gốc nhãn Streamlit

Số issue từng có nhãn `ai-review` là **213**.

Nguồn gốc mỗi nhãn hiện tại lấy từ event `labeled` cuối cùng của nhãn đó. Login chứa `bot` được tính là bot. Dataset loại nhãn xác định được là do bot gắn và giữ nhãn thiếu event hoặc thiếu actor.

| Họ nhãn | Cuối do người gắn | Cuối do bot gắn | Cuối chưa rõ | Lượt bot gắn | Lượt người gỡ nhãn bot |
|---|---:|---:|---:|---:|---:|
| `type:` | 2398 | 82 | 532 | 90 | 8 |
| `feature:` | 1791 | 268 | 233 | 271 | 3 |
| `area:` | 332 | 175 | 70 | 177 | 2 |

## Phân bố component

| Component | Dev | Test |
|---|---:|---:|
| `data_display` | 208 | 43 |
| `charts_media` | 145 | 25 |
| `input_widgets` | 284 | 63 |
| `layout_navigation` | 184 | 36 |
| `text_status_theming` | 119 | 35 |
| `runtime_state` | 113 | 16 |
| `platform_integration` | 172 | 39 |
| `multi` | 108 | 30 |
| `other` | 0 | 0 |
| Thiếu nhãn component | 1067 | 313 |
