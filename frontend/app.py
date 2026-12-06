from __future__ import annotations

import sys
from pathlib import Path
# 将当前文件所在目录的上一级（项目根目录）加入 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
"""Streamlit 多页应用入口。

启动：
    streamlit run frontend/app.py
"""



import streamlit as st

from frontend.common import inject_css

st.set_page_config(
    page_title="C 语言学习辅导 AI 助教",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_css()

pages = [
    st.Page("pages/home.py", title="首页", icon="🏠", default=True),
    st.Page("pages/ask.py", title="知识点问答", icon="💬"),
    st.Page("pages/mistake_add.py", title="错题录入", icon="➕"),
    st.Page("pages/mistakes.py", title="错题列表", icon="🗂️"),
    st.Page("pages/practice.py", title="巩固练习", icon="🎯"),
    st.Page("pages/stats.py", title="学习统计", icon="📈"),
]

navigation = st.navigation(pages, position="sidebar")
navigation.run()
