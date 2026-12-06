from __future__ import annotations

import streamlit as st

from frontend.common import (
    ApiError,
    config_snapshot,
    get,
    knowledge_points,
    kp_label,
    offline_banner,
    page_header,
    post,
    show_api_error,
)

page_header(
    "PROGRESS · SIGNALS",
    "学习统计",
    "练习记录由后端 SQLite 保存，不再依赖浏览器 localStorage。正确率低的知识点就是下一步的练习重点。",
)
config = config_snapshot()
offline_banner(config)
cleared = st.session_state.pop("stats_cleared", None)
if cleared is not None:
    st.success(f"已清空 {cleared} 条练习记录")

points = knowledge_points()
point_map = {item["id"]: item for item in points}

try:
    stats_data = get("/api/stats")
    by_kp = stats_data.get("by_knowledge_point", {})
except ApiError as exc:
    show_api_error(exc)
    by_kp = {}

try:
    weak = get("/weak-points")
except ApiError as exc:
    show_api_error(exc)
    weak = []

total_attempts = sum(int(item.get("total", 0)) for item in by_kp.values())
total_correct = sum(int(item.get("correct", 0)) for item in by_kp.values())
accuracy = (total_correct / total_attempts * 100) if total_attempts else 0.0

col1, col2, col3 = st.columns(3)
col1.metric("练习题数", total_attempts)
col2.metric("答对题数", total_correct)
col3.metric("总正确率", f"{accuracy:.1f}%")

st.divider()
st.subheader("按知识点")
if by_kp:
    rows = []
    for kp_id, item in sorted(
        by_kp.items(),
        key=lambda pair: (-int(pair[1].get("total", 0)), pair[0]),
    ):
        rows.append(
            {
                "知识点": kp_label(kp_id, point_map),
                "练习次数": int(item.get("total", 0)),
                "答对次数": int(item.get("correct", 0)),
                "正确率": f"{float(item.get('accuracy', 0)) * 100:.1f}%",
            }
        )
    st.dataframe(rows)
else:
    st.info("还没有练习记录。去“巩固练习”做一道题吧。")
    st.page_link("pages/practice.py", label="开始练习 →")

st.divider()
st.subheader("错题薄弱点")
st.caption("来自错题录入接口的计数；数字越大，说明该知识点错题越多。")
if weak:
    weak_rows = [
        {
            "知识点": kp_label(item["knowledge_point_id"], point_map),
            "错题数": int(item["count"]),
        }
        for item in weak
    ]
    st.dataframe(weak_rows)
else:
    st.caption("暂无错题记录。")

st.divider()
with st.expander("清空练习记录"):
    st.caption("只清空答题/判题记录，不删除错题。原 stats 页的“清空记录”按钮在这里。")
    confirmed = st.checkbox("我确认清空所有练习记录", key="confirm_clear_stats")
    if st.button("清空记录", disabled=not confirmed, key="clear_stats"):
        try:
            result = post("/api/stats/reset")
            st.session_state["stats_cleared"] = result.get("deleted", 0)
            st.rerun()
        except ApiError as exc:
            show_api_error(exc)
