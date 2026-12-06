# -*- coding: utf-8 -*-
"""Pydantic 模型：请求/响应结构 + 字段校验。"""
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


# ----------------------- 错题 -----------------------
class WrongQuestionCreate(BaseModel):
    question_text: str = Field(..., min_length=1, description="题干，必填")
    my_answer: str = Field("", description="学生答案")
    correct_answer: str = Field("", description="正确答案")
    error_reason: str = Field("", description="错误原因")
    knowledge_point_id: Optional[str] = Field(
        None, description="手动指定知识点；为空则由 LLM 归类"
    )


class WrongQuestionResponse(BaseModel):
    id: int
    question_text: str
    my_answer: str
    correct_answer: str
    error_reason: str
    knowledge_point_id: Optional[str]
    created_at: str


# ----------------------- 薄弱点 -----------------------
class WeakPoint(BaseModel):
    knowledge_point_id: str
    count: int


# ----------------------- 出题 -----------------------
class ExerciseRequest(BaseModel):
    knowledge_point_id: str = Field(..., description="18 个知识点之一")
    difficulty: str = Field("medium", description="easy | medium | hard")

    @field_validator("difficulty")
    @classmethod
    def _check_difficulty(cls, v: str) -> str:
        v = (v or "medium").strip().lower()
        if v not in {"easy", "medium", "hard"}:
            raise ValueError("difficulty 只能是 easy / medium / hard")
        return v


class ExerciseResponse(BaseModel):
    """LLM 输出的强约束结构：校验失败即 422，坏数据不进前端。"""
    question: str = Field(..., min_length=5)
    options: List[str] = Field(..., min_length=4, max_length=4)
    correct_option: str
    explanation: str = ""
    difficulty: str = "medium"

    @field_validator("correct_option")
    @classmethod
    def _normalize_correct(cls, v: str) -> str:
        v = (v or "").strip().upper()
        if not v or v[0] not in "ABCD":
            raise ValueError("correct_option 必须是 A/B/C/D 之一")
        return v[0]

    @field_validator("options")
    @classmethod
    def _non_empty_options(cls, v: List[str]) -> List[str]:
        if any(not str(o).strip() for o in v):
            raise ValueError("options 中不能有空选项")
        return v


# ----------------------- 问答 -----------------------
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)


class AskResponse(BaseModel):
    answer: str


# ----------------------- 判题 -----------------------
class JudgeRequest(BaseModel):
    user_answer: str
    correct_option: str
    options: Optional[List[str]] = None


class JudgeResponse(BaseModel):
    correct: bool
    user_letter: str
    correct_letter: str