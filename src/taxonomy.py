"""Taxonomy: gộp nhãn feature:* của Streamlit thành nhóm thành phần (component group).

Định nghĩa CHỈ dựa trên tên nhãn (2026-11-17), trước khi chạy bất kỳ model nào, để tránh chỉnh
taxonomy theo kết quả. Nhãn feature:* không có trong bảng → nhóm "other".
Chỉ dùng nhãn do NGƯỜI gắn (event `labeled` cuối cùng của nhãn đó không phải bot): Streamlit có
workflow ai-issue-triage.yml cho github-actions[bot] tự gắn type/feature/area theo gợi ý của LLM.
"""
from __future__ import annotations

GROUPS: dict[str, dict] = {
    "data_display": {
        "description": "Tabular/data display: dataframes, data editor, column config, tables, metrics, JSON.",
        "labels": ["st.dataframe", "st.data_editor", "st.column_config", "st.table", "st.metric", "st.json"],
    },
    "charts_media": {
        "description": "Charts, maps and media elements: built-in and third-party charts, images, audio, video, PDF.",
        "labels": ["builtin-charts", "charts", "st.altair_chart", "st.bokeh_chart", "st.echarts_chart",
                   "st.graphviz_chart", "st.map", "st.mermaid_chart", "st.plotly_chart", "st.pydeck_chart",
                   "st.pyplot", "st.vega_lite_chart", "st.image", "st.audio", "st.video", "st.pdf", "st.logo"],
    },
    "input_widgets": {
        "description": "Input widgets and forms: buttons, selects, text/number/date inputs, sliders, uploaders, chat input.",
        "labels": ["st.button", "st.audio_input", "st.camera_input", "st.chat_input", "st.checkbox",
                   "st.color_picker", "st.date_input", "st.datetime_input", "st.download_button", "st.feedback",
                   "st.file_uploader", "st.form", "st.form_submit_button", "st.link_button", "st.menu_button",
                   "st.multiselect", "st.number_input", "st.pills", "st.radio", "st.segmented_control",
                   "st.select_slider", "st.selectbox", "st.slider", "st.text_area", "st.text_input",
                   "st.time_input", "st.toggle"],
    },
    "layout_navigation": {
        "description": "Layout containers and app navigation: columns, containers, tabs, sidebar, dialogs, multipage apps, page config, query params.",
        "labels": ["st.columns", "st.container", "st.dialog", "st.divider", "st.empty", "st.expander",
                   "st.popover", "st.sidebar", "st.tabs", "st.pagination", "multipage-apps", "st.navigation",
                   "st.Page", "st.page_link", "st.switch_page", "app-menu", "st.set_page_config", "query-params"],
    },
    "text_status_theming": {
        "description": "Text, markdown, status messages and visual theming: markdown, write, code, alerts, toasts, spinners, chat messages, themes.",
        "labels": ["markdown", "st.badge", "st.caption", "st.code", "st.echo", "st.header", "st.help", "st.html",
                   "st.latex", "st.text", "st.title", "st.write", "st.write_stream", "theming", "st.error",
                   "st.exception", "st.info", "st.success", "st.warning", "st.toast", "st.spinner", "st.status",
                   "st.progress", "st.balloons", "st.snow", "st.chat_message", "tooltip", "magic"],
    },
    "runtime_state": {
        "description": "Execution model and state: caching, session state, reruns, fragments, callbacks, file watcher.",
        "labels": ["cache", "cache-hash-func", "runtime", "state", "st.session_state", "st.fragment",
                   "parallel-fragments", "st.rerun", "st.stop", "st.context", "file-watcher", "callbacks"],
    },
    "platform_integration": {
        "description": "Deployment and integration: Community Cloud, auth/login, secrets, connections, config, CLI, embedding, custom components, app testing, static files.",
        "labels": ["community-cloud", "authentication", "st.login", "st.user", "st.secrets", "connections",
                   "config", "cli", "embedding", "custom-components", "app-testing", "static-file-serving", "st.App"],
    },
}

LABEL_TO_GROUP: dict[str, str] = {
    f"feature:{label}": group for group, spec in GROUPS.items() for label in spec["labels"]
}
GROUP_NAMES: list[str] = list(GROUPS)
GROUP_DESCRIPTIONS: dict[str, str] = {g: spec["description"] for g, spec in GROUPS.items()}

assert len(LABEL_TO_GROUP) == sum(len(s["labels"]) for s in GROUPS.values()), "nhãn bị lặp giữa các nhóm"


def group_of(feature_labels: list[str]) -> str | None:
    """Nhóm của 1 issue từ danh sách nhãn feature:* (đã lọc chỉ nhãn người gắn).

    - không có nhãn feature -> None (không thuộc bài toán)
    - mọi nhãn rơi vào đúng 1 nhóm -> nhóm đó (nhãn không có trong bảng tính là "other")
    - rơi vào ≥2 nhóm khác nhau -> "multi" (loại khỏi đánh giá single-label, nhưng vẫn đếm)
    """
    if not feature_labels:
        return None
    groups = {LABEL_TO_GROUP.get(label, "other") for label in feature_labels}
    if len(groups) > 1:
        groups.discard("other")  # nhãn lạ đi kèm nhãn đã biết -> theo nhãn đã biết
    return groups.pop() if len(groups) == 1 else "multi"
