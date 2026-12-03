"""数据结构定义（Pydantic v2）。

这一层是"约束"的第一道门：
- 字段缺失 / 类型不对 / 取值越界  → Pydantic 报错 → 接口返回 422
- 字段之间自相矛盾（如单选题的 answer 不在选项里）→ model_validator 报错 → 422

注意：Exercise 里带 answer 和 test_cases，属于"内部数据"，
绝对不能原样返回给前端，要用 ExercisePublic 脱敏。
"""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ExerciseType = Literal["single_choice", "fill_blank", "code"]


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Literal["A", "B", "C", "D"]
    text: str = Field(min_length=1, max_length=200)


class TestCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stdin: str = ""
    expected_stdout: str = Field(max_length=2000)
    note: str | None = None


class Exercise(BaseModel):
    """一道题。由大模型生成，必须通过这里的全部校验才能入库。"""

    # 允许模型多返回字段（ignore），但缺少必需字段一定报错
    model_config = ConfigDict(extra="ignore")

    exercise_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    knowledge_point_id: str = Field(min_length=1, max_length=40)
    type: ExerciseType
    difficulty: int = Field(ge=1, le=5)
    stem: str = Field(min_length=5, max_length=800)
    code_snippet: str | None = Field(default=None, max_length=2000)
    options: list[Option] = Field(default_factory=list, max_length=4)
    answer: str = Field(min_length=1, max_length=3000)
    explanation: str = Field(min_length=5, max_length=1500)
    test_cases: list[TestCase] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def check_consistency(self) -> "Exercise":
        """跨字段校验：这是"422 校验"里最容易被问到的部分。"""
        if self.type == "single_choice":
            if len(self.options) < 2:
                raise ValueError("单选题至少需要 2 个选项")
            keys = [o.key for o in self.options]
            if len(set(keys)) != len(keys):
                raise ValueError("选项 key 不能重复")
            if self.answer.strip().upper() not in keys:
                raise ValueError("answer 必须是某个选项的 key（如 A）")
            if self.test_cases:
                raise ValueError("单选题不应包含 test_cases")

        elif self.type == "code":
            if not self.test_cases:
                raise ValueError("编程题至少需要 1 个测试用例")
            if self.options:
                raise ValueError("编程题不应包含 options")
            if not self.answer.strip():
                raise ValueError("编程题必须提供参考答案")

        elif self.type == "fill_blank":
            if self.options:
                raise ValueError("填空题不应包含 options")

        return self


class ExercisePublic(BaseModel):
    """返回给前端的题目：没有 answer、没有 test_cases、没有解析。"""

    exercise_id: str
    knowledge_point_id: str
    type: ExerciseType
    difficulty: int
    stem: str
    code_snippet: str | None = None
    options: list[Option] = []

    @classmethod
    def from_exercise(cls, ex: Exercise) -> "ExercisePublic":
        return cls(
            exercise_id=ex.exercise_id,
            knowledge_point_id=ex.knowledge_point_id,
            type=ex.type,
            difficulty=ex.difficulty,
            stem=ex.stem,
            code_snippet=ex.code_snippet,
            options=ex.options,
        )


class GenerateRequest(BaseModel):
    """出题请求。参数错误由 FastAPI 自动返回 422（第一层 422）。"""

    model_config = ConfigDict(extra="forbid")

    knowledge_point_id: str = Field(min_length=1, max_length=40)
    difficulty: int = Field(ge=1, le=5)
    type: ExerciseType | None = None          # 不传则按知识点默认题型
    weak_points: list[str] = Field(default_factory=list, max_length=5)
    recent_stems: list[str] = Field(default_factory=list, max_length=5)


class Submission(BaseModel):
    """作答：选择题/填空题用 answer，编程题用 code。"""

    model_config = ConfigDict(extra="forbid")

    answer: str | None = Field(default=None, max_length=3000)
    code: str | None = Field(default=None, max_length=20000)


class CaseResult(BaseModel):
    """编程题单个用例的结果，给前端展示"第几个用例错了"。"""

    index: int
    passed: bool
    stdin: str | None = None
    expected: str | None = None
    actual: str | None = None
    stderr: str | None = None


class JudgeResult(BaseModel):
    """判题结果。字段是对外契约，A 的统计和 B 的错题归类都依赖它。"""

    exercise_id: str
    knowledge_point_id: str
    is_correct: bool
    score: float = Field(ge=0, le=1)
    error_type: Literal[
        "none",
        "wrong_answer",
        "compile_error",
        "runtime_error",
        "timeout",
        "wrong_output",
    ]
    message: str
    cases: list[CaseResult] = []
    explanation: str = ""
    correct_answer: str = ""
