from __future__ import annotations

import streamlit as st

from frontend.common import (
    API_BASE,
    ApiError,
    config_snapshot,
    get,
    offline_banner,
    page_header,
    show_api_error,
)

page_header(
    "C · TUTOR",
    "把错题变成下一道练习题",
    "知识点问答、错题归类、针对性练习、学习统计，全部围绕《C 语言程序设计》一门课。",
)

config = config_snapshot()
offline_banner(config)

health = {}
try:
    health = get("/api/health")
    backend_online = True
except ApiError:
    backend_online = False

col1, col2, col3, col4 = st.columns(4)
col1.metric("知识点", health.get("knowledge_points", "—"))
col2.metric("判题编译器", "可用" if health.get("compiler") else "未安装")
col3.metric("后端", "在线" if backend_online else "离线")
col4.metric("模型模式", "离线演示" if config.get("offline_mode") else "真实模型")

if not backend_online:
    st.error(
        f"后端没有响应：{API_BASE}。请确认后端已启动；"
        "本地运行 `bash run.sh` / `run.bat`，"
        "Docker 下检查前端容器的 `BACKEND_URL` 是否指向 `http://backend:8000`。"
    )

st.divider()
st.subheader("开始学习")

cards = [
    ("💬", "知识点问答", "围绕 18 个 C 语言知识点提问，超出范围会被拒绝。", "pages/ask.py"),
    ("➕", "错题录入", "粘贴题干，自动归类或手动指定知识点。", "pages/mistake_add.py"),
    ("🗂️", "错题列表", "按知识点回看错题、答案和错因。", "pages/mistakes.py"),
    ("🎯", "巩固练习", "按薄弱点生成单选题，提交后立即判题并保存记录。", "pages/practice.py"),
    ("📈", "学习统计", "查看每个知识点的练习次数、正确率和薄弱点。", "pages/stats.py"),
    ("🧪", "接口自检", "检查后端健康状态和模型连通性。", None),
]

for row in range(0, len(cards), 3):
    columns = st.columns(3)
    for column, (icon, title, description, page) in zip(columns, cards[row : row + 3]):
        with column:
            with st.container(border=True):
                st.markdown(f"### {icon} {title}")
                st.write(description)
                if page:
                    st.page_link(page, label="打开 →")
                else:
                    st.caption("见下方“接口自检”")

with st.expander("接口自检 / 运行状态"):
    st.caption(f"API Base：`{API_BASE}`")
    if st.button("检查 /ping、/api/health、/", key="check_health"):
        try:
            with st.spinner("检查中…"):
                ping = get("/ping")
                health_data = get("/api/health")
                root = get("/")
            st.json({"ping": ping, "api/health": health_data, "root": root})
        except ApiError as exc:
            show_api_error(exc)

    if st.button("测试模型连接 /config/test", key="check_llm"):
        try:
            with st.spinner("请求模型中…"):
                result = get("/config/test")
            if result.get("ok"):
                st.success("模型连接正常")
            else:
                st.warning(result.get("error", "模型不可用"))
            st.json(result)
        except ApiError as exc:
            show_api_error(exc)

    st.link_button("打开 FastAPI 文档", f"{API_BASE}/docs")

st.caption(
    "提示：两个原后端现在共用一个 FastAPI 入口（8000）；"
    "Streamlit 前端默认在 8501。"
)
