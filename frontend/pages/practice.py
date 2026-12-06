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
    "PRACTICE · LOOP",
    "巩固练习",
    "按知识点或错题薄弱点生成单选题。提交后由后端判题并保存到 SQLite。",
)
config = config_snapshot()
offline_banner(config)

points = knowledge_points()
if not points:
    st.error("读取不到知识点列表，请确认后端已启动。")
    st.stop()

point_map = {item["id"]: item for item in points}
if "practice_exercise" not in st.session_state:
    st.session_state.practice_exercise = None
if "practice_result" not in st.session_state:
    st.session_state.practice_result = None


def generate_exercise(kp_id: str, difficulty: int) -> None:
    try:
        with st.spinner("正在生成题目…"):
            exercise = post(
                "/api/exercises",
                json={
                    "knowledge_point_id": kp_id,
                    "difficulty": difficulty,
                    "type": "single_choice",
                },
            )
        st.session_state.practice_exercise = exercise
        st.session_state.practice_result = None
    except ApiError as exc:
        show_api_error(exc)


col1, col2, col3 = st.columns([2, 1, 1])
with col1:
    selected_kp = st.selectbox(
        "知识点",
        options=list(point_map),
        format_func=lambda kp_id: kp_label(kp_id, point_map),
        key="practice_kp",
    )
with col2:
    difficulty = st.selectbox("难度", [1, 2, 3, 4, 5], index=1, key="practice_difficulty")
with col3:
    st.write("")
    st.write("")
    generate_clicked = st.button("生成题目", type="primary", key="generate_exercise")

if generate_clicked:
    generate_exercise(selected_kp, difficulty)

weak_clicked = st.button("按我的错题出题", key="generate_from_weak")
if weak_clicked:
    try:
        with st.spinner("读取薄弱点…"):
            weak = get("/weak-points")
    except ApiError as exc:
        show_api_error(exc)
        weak = []
    if not weak:
        st.warning("还没有可用于出题的错题，先录入一道错题吧。")
    else:
        top = weak[0]
        st.info(f"优先针对：{kp_label(top['knowledge_point_id'], point_map)}（{top['count']} 条错题）")
        generate_exercise(top["knowledge_point_id"], difficulty)

exercise = st.session_state.practice_exercise
if exercise:
    st.divider()
    with st.container(border=True):
        st.caption(
            f"{kp_label(exercise.get('knowledge_point_id'), point_map)}"
            f" · 难度 {exercise.get('difficulty')} · {exercise.get('type')}"
        )
        st.markdown("#### " + exercise.get("stem", ""))
        if exercise.get("code_snippet"):
            st.code(exercise["code_snippet"], language="c")

        options = exercise.get("options") or []
        option_map = {item["key"]: item["text"] for item in options}
        with st.form("submit_answer_form"):
            if options:
                choice = st.radio(
                    "选择答案",
                    options=list(option_map),
                    format_func=lambda key: f"{key}. {option_map[key]}",
                    key="practice_choice",
                )
            else:
                choice = st.text_input("你的答案", key="practice_free_answer")
            submitted = st.form_submit_button("提交答案", type="primary")

        if submitted:
            answer = choice
            if not answer:
                st.warning("请先选择或填写答案。")
            else:
                try:
                    with st.spinner("判题中…"):
                        result = post(
                            f"/api/exercises/{exercise['exercise_id']}/submit",
                            json={"answer": answer},
                        )
                    st.session_state.practice_result = result
                except ApiError as exc:
                    show_api_error(exc)

        result = st.session_state.practice_result
        if result:
            if result.get("is_correct"):
                st.success(result.get("message", "回答正确"))
            else:
                st.error(result.get("message", "回答错误"))
            if result.get("correct_answer"):
                st.write(f"**正确答案：** {result['correct_answer']}")
            if result.get("explanation"):
                st.write("**解析：**")
                st.write(result["explanation"])

st.divider()
with st.expander("兼容旧版 A 出题 / 判题接口"):
    st.caption(
        "这两个按钮保留原 8001 后端的 `/generate-exercise` 与 `/judge` 路径，"
        "便于旧调用方和验收脚本直接验证。"
    )
    compat_kp = st.selectbox(
        "旧接口知识点",
        options=list(point_map),
        format_func=lambda kp_id: kp_label(kp_id, point_map),
        key="compat_kp",
    )
    compat_difficulty = st.selectbox(
        "旧接口难度",
        ["easy", "medium", "hard"],
        index=1,
        key="compat_difficulty",
    )
    if st.button("调用 /generate-exercise", key="compat_generate"):
        try:
            with st.spinner("调用旧接口…"):
                data = post(
                    "/generate-exercise",
                    json={"knowledge_point_id": compat_kp, "difficulty": compat_difficulty},
                )
            st.json(data)
        except ApiError as exc:
            show_api_error(exc)

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        compat_user = st.text_input("你的答案", value="A", key="compat_user")
    with c2:
        compat_correct = st.text_input("正确答案", value="A", key="compat_correct")
    if st.button("调用 /judge", key="compat_judge"):
        try:
            data = post(
                "/judge",
                json={
                    "user_answer": compat_user,
                    "correct_option": compat_correct,
                    "options": ["A", "B", "C", "D"],
                },
            )
            st.json(data)
        except ApiError as exc:
            show_api_error(exc)
