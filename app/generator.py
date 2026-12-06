"""出题流水线：调用模型 → 解析 → 校验 → 自检 → （失败则）重试。

这是"422 校验"的第二层：
    请求参数错    → FastAPI 自动 422
    模型输出不合格 → 这里捕获，重试若干次仍不合格 → 抛 GenerationError → 接口返回 422
"""

from __future__ import annotations

import re

from pydantic import ValidationError

from . import catalog, judge, llm, offline
from .config import allow_rule_fallback, settings
from .prompts import build_messages, build_retry_message
from .schemas import Exercise, GenerateRequest


class GenerationError(RuntimeError):
    """模型多次输出仍不满足约束。"""

    def __init__(self, errors: list[str], attempts: int):
        self.errors = errors
        self.attempts = attempts
        super().__init__(f"连续 {attempts} 次生成未通过校验")


def _format_validation_error(exc: ValidationError) -> list[str]:
    msgs = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "(root)"
        msgs.append(f"{loc}: {err.get('msg', '')}")
    return msgs


def _repair(data: dict, req: GenerateRequest) -> dict:
    """对模型的常见小毛病做可控修补；修补不了的交给 Pydantic 报错。"""
    ex_type = req.type or "single_choice"
    data["type"] = data.get("type", ex_type)

    # 选择题答案常写成 "A."、"（A）"，统一成 "A"
    if data.get("type") == "single_choice":
        ans = str(data.get("answer", "")).strip().upper()
        match = re.search(r"[ABCD]", ans)
        if match:
            data["answer"] = match.group(0)

    # 知识点、难度是请求侧的元数据，以请求为准（模型经常抄错）
    data["knowledge_point_id"] = req.knowledge_point_id
    data["difficulty"] = req.difficulty

    # 模型常把 code_snippet 写成空字符串，规范成 None
    if data.get("code_snippet") in ("", "null"):
        data["code_snippet"] = None

    return data


def generate(req: GenerateRequest) -> tuple[Exercise, dict]:
    """返回 (题目, 元信息)。元信息包含尝试次数、警告，便于日志与答辩展示。"""
    # 兼容旧英文 id，并让生成结果统一落在 C01–C18 上。
    req = req.model_copy(
        update={"knowledge_point_id": catalog.normalize(req.knowledge_point_id)}
    )
    kp = catalog.get(req.knowledge_point_id)
    if kp is None:
        raise GenerationError([f"知识点不存在：{req.knowledge_point_id}"], 0)

    ex_type = req.type or "single_choice"

    # 没有 Key 且允许兜底：返回结构合法的离线示例，保证课堂演示可用。
    if allow_rule_fallback():
        exercise = offline.make_exercise(kp, req.difficulty, ex_type)
        return exercise, {
            "attempts": 0,
            "warnings": ["未配置 LLM_API_KEY，使用离线示例题"],
            "offline": True,
            "raw_length": 0,
        }

    base_messages = build_messages(
        kp,
        req.difficulty,
        ex_type,
        req.weak_points,
        req.recent_stems,
    )

    errors: list[str] = []
    warnings: list[str] = []
    last_raw = ""

    for attempt in range(1, settings.gen_max_retries + 2):
        messages = list(base_messages)
        if errors:
            messages.append(build_retry_message(errors))

        try:
            last_raw = llm.chat(messages)
        except llm.LLMError:
            raise  # 网络/鉴权问题不重试，直接交给接口层返回 502

        try:
            data = llm.parse_json(last_raw)
            data = _repair(data, req)
            exercise = Exercise.model_validate(data)
        except (ValueError, ValidationError) as exc:
            if isinstance(exc, ValidationError):
                errors = _format_validation_error(exc)
            else:
                errors = [str(exc)]
            continue

        # 题型必须与请求一致，否则"约束"就失效了
        if exercise.type != ex_type:
            errors = [f"题型应为 {ex_type}，模型返回 {exercise.type}"]
            continue

        # 编程题自检：用参考答案跑测试用例，防止题目自相矛盾
        if exercise.type == "code":
            from .sandbox import CompilerUnavailable, has_compiler

            if has_compiler():
                ok, reason = judge.check_reference(exercise)
                if not ok:
                    errors = [f"题目自检失败：{reason}"]
                    continue
            else:
                warnings.append("服务器无 C 编译器，已跳过参考答案自检")

        return exercise, {
            "attempts": attempt,
            "warnings": warnings,
            "raw_length": len(last_raw),
        }

    raise GenerationError(errors or ["模型输出无法解析"], settings.gen_max_retries + 1)
