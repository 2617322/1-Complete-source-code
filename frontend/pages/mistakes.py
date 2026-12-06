from __future__ import annotations

import streamlit as st

from frontend.common import (
    ApiError,
    format_time,
    get,
    knowledge_points,
    kp_label,
    page_header,
    show_api_error,
)

page_header(
    "MISTAKE · REVIEW",
    "错题列表",
    "按时间倒序查看已经录入的错题。题目文本按纯文本显示，避免把用户输入当成 HTML。",
)

points = knowledge_points()
point_map = {item["id"]: item for item in points}

col1, col2 = st.columns([1, 3])
with col1:
    limit = st.selectbox("每次条数", [20, 50, 100], index=1, key="mistake_limit")
with col2:
    st.write("")
    st.write("")
    refresh = st.button("刷新列表", key="refresh_mistakes")

filter_kp = st.selectbox(
    "按知识点筛选",
    ["全部知识点"] + list(point_map),
    format_func=lambda value: "全部知识点" if value == "全部知识点" else kp_label(value, point_map),
    key="mistake_filter",
)

try:
    rows = get("/wrong-questions", params={"limit": limit})
except ApiError as exc:
    show_api_error(exc)
    rows = []

if filter_kp != "全部知识点":
    rows = [row for row in rows if row.get("knowledge_point_id") == filter_kp]

if not rows:
    st.info("还没有符合条件的错题。先录入一道吧。")
    st.page_link("pages/mistake_add.py", label="去录入错题 →")
else:
    st.caption(f"共显示 {len(rows)} 条（最多请求 {limit} 条）")
    for row in rows:
        with st.container(border=True):
            top_left, top_right = st.columns([4, 1])
            with top_left:
                st.write(row.get("question_text") or "（无题干）")
            with top_right:
                st.caption(format_time(row.get("created_at")))
            st.caption(kp_label(row.get("knowledge_point_id"), point_map))
            st.write(f"**我的答案：** {row.get('my_answer') or '（未填写）'}")
            st.write(f"**正确答案：** {row.get('correct_answer') or '（未填写）'}")
            st.write(f"**错因：** {row.get('error_reason') or '（未填写）'}")

st.caption("提示：错题数据保存在 data/c_tutor.db，刷新页面不会丢。")
