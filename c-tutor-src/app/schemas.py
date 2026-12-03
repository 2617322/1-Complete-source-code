# -*- coding: utf-8 -*-
"""数据结构与校验。

这一层是"模型输出不稳定"的第一道闸：任何进入数据库的分类结果，
必须先通过 coerce() 的结构 + 业务双重校验。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

QTYPES = ("single_choice", "fill_blank", "output_prediction",
          "error_finding", "code_writing", "unknown")
REASONS = ("概念不清", "语法不熟", "逻辑错", "粗心", "不会读题", "未分类")
FALLBACK_KP = "C18"


@dataclass
class ClassifyResult:
    kp_id: Optional[str]
    qtype: str = "unknown"
    difficulty: int = 2
    reason_tag: str = "未分类"
    confidence: float = 0.0
    evidence: str = ""
    out_of_scope: bool = False
    need_review: bool = False
    degraded: bool = False       # True 表示走的是规则兜底，不是模型给的
    attempts: int = 1
    model: str = ""
    mistake_id: Optional[int] = None
    errors: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _clamp(value: Any, low: float, high: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def coerce(payload: dict, kp_ids: set, threshold: float = 0.6) -> tuple:
    """把模型返回的 dict 规整成 ClassifyResult，并返回非法项列表。

    非法项非空时，调用方应当重试；重试仍失败则走兜底，而不是把脏数据写库。
    """
    errors: list = []
    raw_kp = payload.get("kp_id")
    out_of_scope = bool(payload.get("out_of_scope"))

    if out_of_scope:
        kp_id = None
    elif raw_kp in kp_ids:
        kp_id = raw_kp
    else:
        errors.append(f"非法 kp_id: {raw_kp!r}")
        kp_id = FALLBACK_KP

    qtype = payload.get("qtype")
    if qtype not in QTYPES:
        errors.append(f"非法 qtype: {qtype!r}")
        qtype = "unknown"

    reason = payload.get("reason_tag")
    if reason not in REASONS:
        reason = "未分类"

    confidence = _clamp(payload.get("confidence"), 0.0, 1.0, 0.5)
    if errors:
        # 结构不合法时不允许高置信度，避免脏数据带着 0.9 混进统计
        confidence = min(confidence, 0.5)

    difficulty = payload.get("difficulty", 2)
    difficulty = difficulty if isinstance(difficulty, int) and 1 <= difficulty <= 3 else 2

    evidence = str(payload.get("evidence") or "")[:60]
    need_review = out_of_scope is False and (confidence < threshold or kp_id == FALLBACK_KP)

    return ClassifyResult(
        kp_id=kp_id, qtype=qtype, difficulty=difficulty, reason_tag=reason,
        confidence=confidence, evidence=evidence, out_of_scope=out_of_scope,
        need_review=need_review, errors=errors,
    ), errors
