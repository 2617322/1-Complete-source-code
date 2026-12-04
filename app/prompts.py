"""出题提示词：把"出题"变成一件可约束、可检查的事。

三层约束思路：
1. 角色与禁令 —— 只出题，不聊天；只输出 JSON。
2. 学科边界 —— 只考指定知识点，难度按 1~5 的明确含义。
3. 可检查的输出 —— 字段固定，答案必须能对上选项，编程题必须带测试用例。
"""

from __future__ import annotations

import json

SYSTEM_PROMPT = """你是《C语言程序设计》课程的出题老师。你只负责出题，不负责聊天，也不要解释题目以外的内容。

必须遵守的规则：
1. 只考查用户指定的那一个知识点，不要扩展到别的章节；题目里用到的语法必须是该知识点之前已经学过的。
2. 输出的 C 代码必须是标准 C99 可编译的完整程序（含 #include <stdio.h> 和 main），不得使用 gets()、未初始化变量、数组越界、未定义行为。
3. 编程题的输入输出只使用整数、字符和简单字符串，禁止浮点数，避免判题误差；输出不要有提示语，只输出结果本身。
4. 单选题固定 4 个选项（A/B/C/D），只有一个正确答案；错误选项必须对应该知识点的典型错误，不能随便编。
5. 解析要讲清"为什么错、错在哪一步"，不超过 150 字。
6. 只输出一个 JSON 对象，不要输出 Markdown 代码块（不要 ```json），不要在 JSON 前后加任何文字。

输出字段：
- knowledge_point_id: 字符串，必须与用户给的知识点 id 完全一致
- type: "single_choice" | "fill_blank" | "code"
- difficulty: 1~5 的整数，必须与用户给的难度一致
- stem: 题干
- code_snippet: 代码阅读题才给，否则为 null
- options: 单选题给 [{"key":"A","text":"..."}]，其他题型为 []
- answer: 单选题填选项字母（如 "A"）；填空题填答案，多个可接受答案用 | 分隔（如 "i++|++i"）；编程题填完整参考程序
- explanation: 解析
- test_cases: 编程题给 [{"stdin":"...","expected_stdout":"..."}]，其他题型为 []
"""

USER_TEMPLATE = """知识点：{name}（id: {kp_id}）
知识点说明：{description}
该知识点的常见错误：{common_errors}
难度：{difficulty}/5（1=概念辨认，2=简单套用，3=读懂代码，4=多步推理，5=综合编程）
题型：{type_hint}
学生最近做错的题（请针对这些薄弱点设计，不要重复）：
{weak_points}
最近已经出过的题干（不要重复）：
{recent_stems}

请出一道题，严格按系统提示中的 JSON 字段输出。"""

TYPE_HINT = {
    "single_choice": "单选题（4 个选项，考查概念辨析或代码输出）",
    "fill_blank": "填空题（填一个表达式、关键字或结果）",
    "code": "编程题（完整 C 程序，带 2~3 个测试用例）",
}

DIFFICULTY_HINT = {
    1: "概念辨认",
    2: "简单套用",
    3: "读懂代码",
    4: "多步推理",
    5: "综合编程",
}


def build_messages(
    kp: dict,
    difficulty: int,
    ex_type: str,
    weak_points: list[str] | None = None,
    recent_stems: list[str] | None = None,
) -> list[dict]:
    """拼出一次出题请求的 messages。"""

    weak = weak_points or []
    recent = recent_stems or []

    weak_text = "\n".join(f"- {w}" for w in weak) if weak else "（暂无）"
    recent_text = "\n".join(f"- {s[:60]}" for s in recent) if recent else "（暂无）"

    user = USER_TEMPLATE.format(
        name=kp["name"],
        kp_id=kp["id"],
        description=kp["description"],
        common_errors="、".join(kp.get("common_errors", [])),
        difficulty=difficulty,
        type_hint=TYPE_HINT.get(ex_type, TYPE_HINT["single_choice"]),
        weak_points=weak_text,
        recent_stems=recent_text,
    )

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def build_retry_message(errors: list[str]) -> dict:
    """把上一次的校验错误回喂给模型，重试成功率会明显提高。"""

    detail = "\n".join(f"- {e}" for e in errors[-3:])
    return {
        "role": "user",
        "content": (
            "上一次的输出没有通过结构校验，错误如下：\n"
            f"{detail}\n"
            "请只输出修正后的 JSON 对象，不要任何解释、不要 Markdown 代码块。"
        ),
    }


def example_payload() -> str:
    """给文档和前端展示用的示例，避免手写 JSON 出错。"""
    return json.dumps(
        {
            "knowledge_point_id": "loop",
            "type": "single_choice",
            "difficulty": 2,
            "stem": "下面程序的输出是什么？",
            "code_snippet": "#include <stdio.h>\nint main(void){int i,s=0;for(i=1;i<=5;i++)s+=i;printf(\"%d\",s);return 0;}",
            "options": [
                {"key": "A", "text": "15"},
                {"key": "B", "text": "10"},
                {"key": "C", "text": "14"},
                {"key": "D", "text": "5"},
            ],
            "answer": "A",
            "explanation": "循环累加 1~5，结果为 15；B 是漏加 5 的常见错误。",
            "test_cases": [],
        },
        ensure_ascii=False,
        indent=2,
    )
