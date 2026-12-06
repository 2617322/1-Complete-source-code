from __future__ import annotations

import streamlit as st

from frontend.common import (
    ApiError,
    config_snapshot,
    knowledge_points,
    kp_label,
    offline_banner,
    page_header,
    post,
    show_api_error,
)

page_header(
    "MISTAKE · INTAKE",
    "错题录入",
    "把做错的题记下来。默认由系统自动归类；也可以手动指定 18 个知识点之一。",
)
config = config_snapshot()
offline_banner(config)

points = knowledge_points()
if not points:
    st.error("读取不到知识点列表，请确认后端已启动。")
    st.stop()

point_map = {item["id"]: item for item in points}
mode = st.radio(
    "归类方式",
    ["自动归类（推荐）", "手动指定知识点"],
    horizontal=True,
    key="add_mode",
)

manual_kp = None
if mode == "手动指定知识点":
    manual_kp = st.selectbox(
        "知识点",
        options=list(point_map),
        format_func=lambda kp_id: kp_label(kp_id, point_map),
        key="add_manual_kp",
    )

with st.form("wrong_question_form", clear_on_submit=False):
    question_text = st.text_area(
        "题干 *",
        placeholder="例如：for(i=0;i<=n;i++) 访问 a[i] 时为什么越界？",
        height=120,
        key="add_question",
    )
    col1, col2 = st.columns(2)
    with col1:
        my_answer = st.text_input("我的答案", key="add_my_answer")
    with col2:
        correct_answer = st.text_input("正确答案", key="add_correct_answer")
    error_reason = st.text_input(
        "错因 / 当时的思路",
        placeholder="例如：以为下标从 1 开始",
        key="add_error_reason",
    )
    submitted = st.form_submit_button("保存错题", type="primary")

if submitted:
    if not question_text.strip():
        st.warning("题干不能为空。")
    else:
        payload = {
            "question_text": question_text.strip(),
            "my_answer": my_answer.strip(),
            "correct_answer": correct_answer.strip(),
            "error_reason": error_reason.strip(),
            "knowledge_point_id": manual_kp,
        }
        try:
            with st.spinner("保存并归类中…"):
                result = post("/wrong-question", json=payload)
            st.session_state["last_added_mistake"] = result
            st.toast("错题已保存", icon="✅")
        except ApiError as exc:
            show_api_error(exc)

last = st.session_state.get("last_added_mistake")
if last:
    st.divider()
    with st.container(border=True):
        st.markdown("#### 最近保存")
        st.write(last.get("question_text", ""))
        st.caption(
            f"知识点：{kp_label(last.get('knowledge_point_id'), point_map)}"
            f" · 时间：{last.get('created_at', '')[:16].replace('T', ' ')}"
        )
        if config.get("offline_mode"):
            st.caption("当前为离线演示模式，归类结果来自关键词兜底，可能不准确。")
    st.page_link("pages/mistakes.py", label="去错题列表查看 →")
