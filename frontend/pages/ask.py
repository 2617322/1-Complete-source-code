from __future__ import annotations

import streamlit as st

from frontend.common import (
    ApiError,
    config_snapshot,
    offline_banner,
    page_header,
    post,
    show_api_error,
)

page_header(
    "ASK · C LANGUAGE",
    "知识点问答",
    "问 C 语言范围内的概念、语法和易错点。模型不可用时，会明确提示离线演示。",
)
config = config_snapshot()
offline_banner(config)

with st.form("ask_form", clear_on_submit=False):
    question = st.text_area(
        "你的问题",
        placeholder="例如：指针和数组有什么区别？sizeof 和 strlen 有什么不同？",
        height=130,
        key="ask_question",
    )
    submitted = st.form_submit_button("发送问题", type="primary")

if submitted:
    if not question.strip():
        st.warning("请先输入问题。")
    else:
        try:
            with st.spinner("正在组织回答…"):
                result = post("/ask", json={"question": question.strip()})
            st.session_state["ask_result"] = result
            st.session_state["ask_question_text"] = question.strip()
        except ApiError as exc:
            show_api_error(exc)

result = st.session_state.get("ask_result")
if result:
    st.divider()
    st.caption(f"问题：{st.session_state.get('ask_question_text', '')}")
    with st.container(border=True):
        st.markdown("#### 回答")
        st.write(result.get("answer", ""))
    if config.get("offline_mode"):
        st.caption("以上为离线演示回答；配置 LLM_API_KEY 后重启后端可获得真实模型回答。")
    if st.button("清空回答", key="clear_ask"):
        st.session_state.pop("ask_result", None)
        st.session_state.pop("ask_question_text", None)
        st.rerun()
