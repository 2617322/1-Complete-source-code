"""无 LLM Key 时的确定性兜底内容。

只在 ``ALLOW_RULE_FALLBACK=true`` 且没有配置 Key 时使用。前端会显示
"离线演示模式"标识，避免把占位内容误认为真实模型结果。
"""

from __future__ import annotations

import uuid

from app.schemas import Exercise, ExerciseType, Option, TestCase


def _short(text: str, limit: int = 160) -> str:
    value = " ".join((text or "").split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def make_exercise(
    kp: dict,
    difficulty: int = 2,
    ex_type: ExerciseType = "single_choice",
) -> Exercise:
    """按知识点生成一道结构合法的离线示例题。"""
    name = kp["name"]
    description = _short(kp.get("description", ""), 150)

    if ex_type == "fill_blank":
        return Exercise(
            exercise_id=uuid.uuid4().hex,
            knowledge_point_id=kp["id"],
            type="fill_blank",
            difficulty=difficulty,
            stem=f"在 C 语言中，「{name}」主要涉及下面哪类内容？请填写“基础语法”或“运行逻辑”。",
            options=[],
            answer="基础语法",
            explanation=f"【离线示例】{description}",
            test_cases=[],
        )

    if ex_type == "code":
        return Exercise(
            exercise_id=uuid.uuid4().hex,
            knowledge_point_id=kp["id"],
            type="code",
            difficulty=difficulty,
            stem="编写一个完整的 C 程序：输出 1 到 3 的整数之和，结果单独占一行。",
            code_snippet=None,
            options=[],
            answer=(
                "#include <stdio.h>\n"
                "int main(void) { printf(\"%d\\n\", 1 + 2 + 3); return 0; }\n"
            ),
            explanation="【离线示例】1 + 2 + 3 = 6。该题用于验证判题链路。",
            test_cases=[TestCase(stdin="", expected_stdout="6\n")],
        )

    return Exercise(
        exercise_id=uuid.uuid4().hex,
        knowledge_point_id=kp["id"],
        type="single_choice",
        difficulty=difficulty,
        stem=f"关于「{name}」，下列说法正确的是？",
        code_snippet=None,
        options=[
            Option(key="A", text="该知识点与 C 语言无关"),
            Option(key="B", text=description or "它属于 C 语言课程的基础内容"),
            Option(key="C", text="该知识点只能在 C++ 中使用"),
            Option(key="D", text="该知识点不属于本课程范围"),
        ],
        answer="B",
        explanation=f"【离线示例】B 项正确：{description}",
        test_cases=[],
    )


def answer_question(question: str) -> str:
    q = (question or "").strip()
    if not q:
        return "请先输入一个 C 语言相关的问题。"
    if "sizeof" in q.lower() or "strlen" in q.lower():
        return (
            "【离线演示】当前未配置 LLM_API_KEY。\n\n"
            "sizeof 是运算符，在编译期计算对象/类型占用的字节数；"
            "strlen 是函数，运行期从首地址数到 '\\0'（不包含 '\\0'）。"
        )
    return (
        "【离线演示】当前未配置 LLM_API_KEY，无法调用真实模型。\n\n"
        f"你的问题是：{q}\n"
        "配置 .env 中的 LLM_API_KEY 后重启后端，即可获得针对 C 语言知识点的真实回答。"
    )
