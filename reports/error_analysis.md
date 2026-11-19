# Phân tích lỗi component

## Nguồn dữ liệu (sha256)

| Tệp nguồn | SHA-256 |
| --- | --- |
| reports/frozen_test_config.json | afda23212cccc660b9e37e87a5d2a88ae4404e3a58ebc0f479594e92763a3c5a |
| reports/llm_test_lock.json | 7d8149df0c326760d04c9bc6f0832db4be2d7c5cd66beea60dc39097c6809f0b |
| reports/results_llm_test.json | eaadb463d03dc9ab0758f193f0c23c337d346c20663af1828069535ff8fc30f3 |
| reports/results_component_baseline.json | ff7e6658e9834a5b5d963509e9edd21793ba4479052cb176b4acea7a94dfc616 |
| reports/llm_test_predictions.csv | 461a1c2c4d9721289f3ad874dece5476a5eb58667d503cd5d2895dd565c33d4f |
| reports/component_baseline_test_predictions.csv | 1337cac5ae676a64d088c00d328696e0e20b73f8d76d0c7a47ffcae288b5c033 |
| data/processed/issues.parquet | 11f4532cd6f7867fe853d08fd9f8cddfc86042f09581515bbdba2ef06687e6ad |
| models/tfidf_component.joblib | 15c39c10997ee4be726c7f5e0b8170e4ccf2c5800e68878ed31c4c60413f3771 |
| prompts/component_v2.md | 56e1ad3cad9338a01624a1b673ad0dd2f9d502605058601750171358b87af0db |

## Ma trận nhầm lẫn LLM

| Thật / Dự đoán | data_display | charts_media | input_widgets | layout_navigation | text_status_theming | runtime_state | platform_integration | no_prediction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| data_display | 40 | 1 | 0 | 0 | 2 | 0 | 0 | 0 |
| charts_media | 0 | 22 | 0 | 2 | 1 | 0 | 0 | 0 |
| input_widgets | 0 | 0 | 61 | 0 | 1 | 0 | 1 | 0 |
| layout_navigation | 0 | 0 | 2 | 33 | 0 | 1 | 0 | 0 |
| text_status_theming | 0 | 2 | 1 | 0 | 30 | 0 | 2 | 0 |
| runtime_state | 0 | 1 | 1 | 1 | 0 | 11 | 2 | 0 |
| platform_integration | 0 | 1 | 1 | 0 | 2 | 3 | 32 | 0 |

## Ma trận nhầm lẫn TF-IDF

| Thật / Dự đoán | data_display | charts_media | input_widgets | layout_navigation | text_status_theming | runtime_state | platform_integration |
| --- | --- | --- | --- | --- | --- | --- | --- |
| data_display | 39 | 2 | 0 | 0 | 2 | 0 | 0 |
| charts_media | 1 | 15 | 3 | 3 | 1 | 0 | 2 |
| input_widgets | 1 | 0 | 56 | 2 | 3 | 0 | 1 |
| layout_navigation | 0 | 0 | 3 | 29 | 2 | 1 | 1 |
| text_status_theming | 0 | 0 | 2 | 1 | 31 | 0 | 1 |
| runtime_state | 0 | 1 | 2 | 0 | 1 | 7 | 5 |
| platform_integration | 1 | 0 | 2 | 0 | 3 | 2 | 31 |

## Các ca LLM sai

| Issue | Tiêu đề | Nhãn thật | LLM | TF-IDF | Confidence | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| [#11933](<https://github.com/streamlit/streamlit/issues/11933>) | \`theme.dataframeHeaderBackgroundColor\` does not extend through scrollbar region | data_display | text_status_theming | data_display | 0.9 | The issue requests a theme setting change for dataframe header background to cover scrollbar area. |
| [#12005](<https://github.com/streamlit/streamlit/issues/12005>) | Make \`st.context.ip\_address\` work with a proxy or load balancer by setting Tornado&#x27;s \`xheaders\` parameter | runtime_state | platform_integration | platform_integration | 0.9 | User requests enabling st.context.ip\_address via Tornado xheaders, a server configuration change for proxy support |
| [#12165](<https://github.com/streamlit/streamlit/issues/12165>) | State not working as expected, at least for checkboxes | runtime_state | input_widgets | input_widgets | 0.92 | Button updates session\_state but checkbox widgets retain their own local state until next rerun; causes mismatch after single interaction. |
| [#12308](<https://github.com/streamlit/streamlit/issues/12308>) | Support \`decimal.Decimal\` in \`st.metric\` | data_display | text_status_theming | data_display | 0.95 | Request to add support for decimal.Decimal to st.metric, which is a text/status component. |
| [#12311](<https://github.com/streamlit/streamlit/issues/12311>) | Make all widgets use the same font size | text_status_theming | input_widgets | layout_navigation | 0.8 | User requests unified font size for input widgets like buttons, selects, pills, segmented control. |
| [#12359](<https://github.com/streamlit/streamlit/issues/12359>) | Error when using st.segmented\_control: ValueError &#x27;content: O is not in list&#x27; at second call to run() | platform_integration | input_widgets | platform_integration | 0.9 | segmented\_control throws ValueError on rerun, a widget bug |
| [#12432](<https://github.com/streamlit/streamlit/issues/12432>) | Using HTML for putting an image (img src=&quot;app/static/imagefile.png&quot;) not working despite all prerequisites present | text_status_theming | charts_media | text_status_theming | 0.9 | Image is a chart/media element; issue is static file serving not loading via HTML |
| [#12443](<https://github.com/streamlit/streamlit/issues/12443>) | Customizable and more informative \`st.column\_config.LineChartColumn\` | data_display | charts_media | data_display | 0.95 | User requests new customization for LineChartColumn and tooltip improvements for chart elements, both in charts\_media. |
| [#12550](<https://github.com/streamlit/streamlit/issues/12550>) | Unable to change the color of a selected cytoscape node in streamlit | platform_integration | charts_media | text_status_theming | 0.92 | User is trying to customize node color in Cytoscape; failure indicates a bug in the chart styling. |
| [#12579](<https://github.com/streamlit/streamlit/issues/12579>) | Separate maxUploadSize configuration for st.chat\_input and st.file\_uploader | input_widgets | platform_integration | input_widgets | 0.92 | Config.toml upload size setting requested to be split by component (chat\_input vs file\_uploader). |
| [#12581](<https://github.com/streamlit/streamlit/issues/12581>) | Confusing comment in button\_group\_test.py for thumbs test | input_widgets | text_status_theming | text_status_theming | 0.6 | Inconsistent comment vs. assertion in test file, indicates a bug in documentation/test. |
| [#12657](<https://github.com/streamlit/streamlit/issues/12657>) | Top navigation makes \`st.logo\` shrink | charts_media | layout_navigation | layout_navigation | 0.95 | st.logo size changes when st.navigation position is top, indicating a layout/rendering issue in top navigation. |
| [#12709](<https://github.com/streamlit/streamlit/issues/12709>) | Connection error | platform_integration | runtime_state | runtime_state | 0.8 | Websocket processing failure indicates a runtime execution issue. |
| [#12838](<https://github.com/streamlit/streamlit/issues/12838>) | Running on Raspberry Pi 4b: illegal hardware instruction  streamlit hello | runtime_state | platform_integration | platform_integration | 0.95 | Crash with illegal hardware instruction on Raspberry Pi indicates platform/architecture compatibility issue. |
| [#12859](<https://github.com/streamlit/streamlit/issues/12859>) | \`st.expander\` fails to display \`st.pdf\` when initialized in a collapsed state | charts_media | layout_navigation | layout_navigation | 0.9 | Issue is about st.expander layout failing to render st.pdf when collapsed. |
| [#12868](<https://github.com/streamlit/streamlit/issues/12868>) | Incorrect error message for width | text_status_theming | charts_media | input_widgets | 0.85 | The issue reports an incorrect/unclear error message for the width parameter, which applies to media/chart components. |
| [#12957](<https://github.com/streamlit/streamlit/issues/12957>) | The configuration of config.toml is inconsistent with localhost and 0.0.0.0 | platform_integration | text_status_theming | text_status_theming | 0.9 | The issue reports that theme settings from config.toml are not applied when accessing via 0.0.0.0, indicating a theming/appearance bug. |
| [#12980](<https://github.com/streamlit/streamlit/issues/12980>) | Support real-time chart updates without rerunning the entire script | runtime_state | charts_media | charts_media | 0.9 | User requests native real‑time/partial updates for chart components such as st.line\_chart. |
| [#13111](<https://github.com/streamlit/streamlit/issues/13111>) | Streamlit Cloud: App randomly crashes with “Oh no. Error running app” after recent updates | platform_integration | runtime_state | platform_integration | 0.6 | Issue involves app crashes during startup, likely related to caching/session state behavior causing runtime failures. |
| [#13155](<https://github.com/streamlit/streamlit/issues/13155>) | Allow \`link\` in \`st.logo\` to link to one of the app pages | charts_media | text_status_theming | layout_navigation | 0.92 | st.logo link feature belongs to text/status theming. |
| [#13162](<https://github.com/streamlit/streamlit/issues/13162>) | Inconsistent margin above the first checkbox/toggle inside a horizontal container inside a column | layout_navigation | input_widgets | input_widgets | 0.95 | The issue is about a margin applied to checkboxes/toggles inside a horizontal container—an input widget layout bug. |
| [#13426](<https://github.com/streamlit/streamlit/issues/13426>) | Nested lists in \`st.html()\` lose their indenting | text_status_theming | platform_integration | text_status_theming | 0.6 | The issue reports a rendering bug in st.html due to a CSS rule affecting list indenting. |
| [#13496](<https://github.com/streamlit/streamlit/issues/13496>) | \`embed\_options=dark\_theme\` is not respected when \`config.toml\` defines any custom theme. | text_status_theming | platform_integration | platform_integration | 0.95 | Embed theme override ignored when config.toml defines a custom theme; embedding behavior issue. |
| [#13853](<https://github.com/streamlit/streamlit/issues/13853>) | Back button doesn&#x27;t work with elements synced with query params | layout_navigation | runtime_state | layout_navigation | 0.9 | Script does not re-execute on browser back, causing query\_params synced elements to stale. |
| [#13970](<https://github.com/streamlit/streamlit/issues/13970>) | st.page\_link does not render external StreamlitPage objects as external links | layout_navigation | input_widgets | layout_navigation | 0.92 | st.page\_link is an input widget; issue is broken behavior with external StreamlitPage objects. |
| [#14155](<https://github.com/streamlit/streamlit/issues/14155>) | PYTHONOPTIMIZE=2 results in a runtime error about missing docstrings. | platform_integration | runtime_state | platform_integration | 0.92 | Running Streamlit with PYTHONOPTIMIZE removes docstrings causing runtime error in config parsing. |
| [#14925](<https://github.com/streamlit/streamlit/issues/14925>) | Allow customizing generic uncaught exception message when client.showErrorDetails=&quot;none&quot; | platform_integration | text_status_theming | platform_integration | 0.8 | User requests a configurable generic error message; it relates to the status/error UI text. |
| [#16139](<https://github.com/streamlit/streamlit/issues/16139>) | Timer.run() receives an extra positional argument with Sentry ThreadingIntegration and st.fragment(run\_every) | runtime_state | layout_navigation | runtime_state | 0.9 | st.fragment(run\_every=…) fails due to ThreadingIntegration; issue is with fragment scheduling, a layout navigation component. |

## Cả hai mô hình cùng sai

| Issue | Tiêu đề | Nhãn thật | LLM | TF-IDF | Confidence | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| [#12005](<https://github.com/streamlit/streamlit/issues/12005>) | Make \`st.context.ip\_address\` work with a proxy or load balancer by setting Tornado&#x27;s \`xheaders\` parameter | runtime_state | platform_integration | platform_integration | 0.9 | User requests enabling st.context.ip\_address via Tornado xheaders, a server configuration change for proxy support |
| [#12165](<https://github.com/streamlit/streamlit/issues/12165>) | State not working as expected, at least for checkboxes | runtime_state | input_widgets | input_widgets | 0.92 | Button updates session\_state but checkbox widgets retain their own local state until next rerun; causes mismatch after single interaction. |
| [#12311](<https://github.com/streamlit/streamlit/issues/12311>) | Make all widgets use the same font size | text_status_theming | input_widgets | layout_navigation | 0.8 | User requests unified font size for input widgets like buttons, selects, pills, segmented control. |
| [#12550](<https://github.com/streamlit/streamlit/issues/12550>) | Unable to change the color of a selected cytoscape node in streamlit | platform_integration | charts_media | text_status_theming | 0.92 | User is trying to customize node color in Cytoscape; failure indicates a bug in the chart styling. |
| [#12581](<https://github.com/streamlit/streamlit/issues/12581>) | Confusing comment in button\_group\_test.py for thumbs test | input_widgets | text_status_theming | text_status_theming | 0.6 | Inconsistent comment vs. assertion in test file, indicates a bug in documentation/test. |
| [#12657](<https://github.com/streamlit/streamlit/issues/12657>) | Top navigation makes \`st.logo\` shrink | charts_media | layout_navigation | layout_navigation | 0.95 | st.logo size changes when st.navigation position is top, indicating a layout/rendering issue in top navigation. |
| [#12709](<https://github.com/streamlit/streamlit/issues/12709>) | Connection error | platform_integration | runtime_state | runtime_state | 0.8 | Websocket processing failure indicates a runtime execution issue. |
| [#12838](<https://github.com/streamlit/streamlit/issues/12838>) | Running on Raspberry Pi 4b: illegal hardware instruction  streamlit hello | runtime_state | platform_integration | platform_integration | 0.95 | Crash with illegal hardware instruction on Raspberry Pi indicates platform/architecture compatibility issue. |
| [#12859](<https://github.com/streamlit/streamlit/issues/12859>) | \`st.expander\` fails to display \`st.pdf\` when initialized in a collapsed state | charts_media | layout_navigation | layout_navigation | 0.9 | Issue is about st.expander layout failing to render st.pdf when collapsed. |
| [#12868](<https://github.com/streamlit/streamlit/issues/12868>) | Incorrect error message for width | text_status_theming | charts_media | input_widgets | 0.85 | The issue reports an incorrect/unclear error message for the width parameter, which applies to media/chart components. |
| [#12957](<https://github.com/streamlit/streamlit/issues/12957>) | The configuration of config.toml is inconsistent with localhost and 0.0.0.0 | platform_integration | text_status_theming | text_status_theming | 0.9 | The issue reports that theme settings from config.toml are not applied when accessing via 0.0.0.0, indicating a theming/appearance bug. |
| [#12980](<https://github.com/streamlit/streamlit/issues/12980>) | Support real-time chart updates without rerunning the entire script | runtime_state | charts_media | charts_media | 0.9 | User requests native real‑time/partial updates for chart components such as st.line\_chart. |
| [#13155](<https://github.com/streamlit/streamlit/issues/13155>) | Allow \`link\` in \`st.logo\` to link to one of the app pages | charts_media | text_status_theming | layout_navigation | 0.92 | st.logo link feature belongs to text/status theming. |
| [#13162](<https://github.com/streamlit/streamlit/issues/13162>) | Inconsistent margin above the first checkbox/toggle inside a horizontal container inside a column | layout_navigation | input_widgets | input_widgets | 0.95 | The issue is about a margin applied to checkboxes/toggles inside a horizontal container—an input widget layout bug. |
| [#13496](<https://github.com/streamlit/streamlit/issues/13496>) | \`embed\_options=dark\_theme\` is not respected when \`config.toml\` defines any custom theme. | text_status_theming | platform_integration | platform_integration | 0.95 | Embed theme override ignored when config.toml defines a custom theme; embedding behavior issue. |

## Nhận xét (người review viết)

_Viết tay sau khi đọc 28 ca LLM sai trên test (257 issue). Mọi con số dưới đây lấy từ `reports/comparison.md`, `reports/results_ensemble.json`, `reports/significance.md` hoặc đếm trực tiếp trong bảng phía trên._

1. **LLM hơn TF-IDF thật, không phải do may.** Macro-F1 0.867 so với 0.771 (+0.096, bootstrap ghép cặp 95% CI [+0.033, +0.163]; McNemar 34 ca chỉ LLM đúng và 13 ca chỉ TF-IDF đúng, p = 0.003). Lợi nhiều nhất ở lớp nhỏ, khó: `runtime_state` F1 0.538 → 0.710, `charts_media` 0.698 → 0.846.
2. **Confidence tự khai của LLM không dùng để định tuyến được.** Cả 257 dự đoán có confidence ≥ 0.6 (trung bình 0.925 ở ca đúng, 0.87 ở ca sai; trung vị ca sai vẫn là 0.9), nên `needs_human` không bật lần nào. Vì vậy định tuyến dựa vào xác suất TF-IDF hoặc sự đồng thuận giữa hai mô hình, không dựa vào điểm LLM tự báo.
3. **Chính sách lai đạt gần bằng LLM với ~1/3 số lần gọi.** TF-IDF trước, chỉ gọi LLM khi xác suất < 0.5 (ngưỡng khoá từ dev): 82/257 issue (31.9%) đi qua LLM, macro-F1 0.865; chênh với LLM-only +0.002, CI [-0.041, +0.047], 10 ca lệch mỗi bên. Đây là cấu hình shadow mode dùng.
4. **Chính sách "hai mô hình đồng ý thì tự động, không thì chuyển người"** tự động 80.2% issue với accuracy 0.947 (macro-F1 0.915) trên phần tự động; 19.8% còn lại cần người. Đây là lựa chọn khi sai nhãn tốn kém hơn công duyệt.
5. **15/28 ca LLM sai thì TF-IDF cũng sai.** Phần lớn là issue nằm giữa hai nhóm, nhãn người gắn cũng có thể đúng theo cả hai cách:
   - Crash/kết nối nằm giữa `runtime_state` và `platform_integration` (#12838 Raspberry Pi, #12709 lỗi websocket, #12005 `st.context` sau proxy).
   - Phần tử nằm trong container: #12859 (`st.pdf` trong `st.expander`, nhãn là media) và #13162 (margin checkbox trong container ngang, nhãn là layout). Người gắn nhãn khi chọn phần tử, khi chọn container, nên quy tắc "phân loại theo phần tử" của prompt không khớp hết.
6. **Khoảng 6 ca LLM sai dù prompt đã liệt kê rõ lệnh thuộc nhóm nào:** `st.metric` (#12308) và theme header của dataframe (#11933) đều thuộc `data_display`; `st.logo` thuộc `charts_media` (#12657, #13155); `st.page_link` thuộc `layout_navigation` (#13970); `st.fragment` thuộc `runtime_state` (#16139). Đây là lỗi làm theo chỉ dẫn của `gpt-oss-20b` ở `reasoning_effort=low`. Model lớn hơn hoặc reasoning cao hơn có thể sửa được nhưng **chưa đo** (cấu hình test đã khoá, không chấm lại).
7. **Một số nhãn thật đáng ngờ:** #12359 (lỗi `st.segmented_control` nhưng nhãn `platform_integration`) và #12581 (comment sai trong file test, nhãn `input_widgets`). Không sửa nhãn sau khi xem test; phân tích độ nhạy chỉ giữ nhãn người gắn đã xác nhận (242/257 issue) cho kết quả tương tự (LLM 0.859, TF-IDF 0.782).
