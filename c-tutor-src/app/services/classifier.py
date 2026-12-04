# -*- coding: utf-8 -*-
"""错题归类服务：整个模块的入口。

调用链：
    标准化输入 -> 渲染提示词 -> 调模型 -> 解析 -> 结构+业务校验
        -> 不合法则带上错误原因重试(最多 3 次)
        -> 仍不合法或调用失败 -> 关键词兜底，标记 degraded 且必须人工复核
        -> 落库（低置信度/C18 进复核队列，不污染掌握度统计）
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..core.config import Settings
from ..db.repository import Repository
from ..prompts import render_prompt
from ..schemas import FALLBACK_KP, ClassifyResult, coerce
from .llm_client import LLMCache, LLMClient, LLMError

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
KP_FILE = ROOT / "data" / "knowledge_points.json"
MAX_ATTEMPTS = 3
CORRECTION_TEMPLATE = (
    "\n\n【上一次输出不合格】\n{errors}\n"
    "请重新输出，务必满足：kp_id 必须取自上面的清单，qtype 与 reason_tag 必须取自枚举。"
)


def load_knowledge_points(path: Path | None = None) -> list:
    data = json.loads(Path(path or KP_FILE).read_text(encoding="utf-8"))
    return data["items"]


def parse_json_loose(text: str):
    """模型偶尔会把 JSON 包在 markdown 代码块里，或者前后带一句解释。"""
    if not text:
        return None
    cleaned = text.strip()
    cleaned = re.sub(r"^" + chr(96) * 3 + r"(?:json)?", "", cleaned).strip()
    cleaned = re.sub(chr(96) * 3 + r"$", "", cleaned).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None


def rule_fallback(stem: str, kps: list) -> tuple:
    """模型不可用时的最后一道防线：关键词命中 + 强制人工复核。

    宁可给一个明显不可信的答案并标记复核，也不要让录入流程直接失败。
    """
    low = stem.lower()
    best_id, best_hits = FALLBACK_KP, 0
    for kp in kps:
        hits = sum(1 for word in kp.get("keywords", []) if word.lower() in low)
        if hits > best_hits:
            best_id, best_hits = kp["id"], hits
    confidence = min(0.4, 0.2 + 0.05 * best_hits)
    return best_id, confidence, f"关键词兜底命中 {best_hits} 个"


class Classifier:
    def __init__(self, settings: Settings | None = None, repo: Repository | None = None,
                 kps: list | None = None, llm=None):
        self.settings = settings or Settings.load(require_key=False)
        self.kps = kps if kps is not None else load_knowledge_points()
        self.kp_ids = {kp["id"] for kp in self.kps}
        self.repo = repo if repo is not None else Repository(self.settings.db_path)
        if llm is not None:
            self.llm = llm
        else:
            cache = LLMCache(self.settings.db_path) if self.settings.cache_enabled else None
            self.llm = LLMClient(self.settings, cache=cache)

    # ---------- 主流程 ----------

    def classify(self, raw_stem: str, raw_answer: str | None = None, *,
                 user_id: str = "demo", persist: bool = True) -> ClassifyResult:
        stem = (raw_stem or "").strip()
        if len(stem) < 4:
            raise ValueError("题干太短，至少 4 个字才能判断知识点")

        system, prompt = render_prompt(stem, raw_answer, self.kps)
        base_prompt = prompt

        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                text = self.llm.call(system, prompt)
            except LLMError as exc:
                log.error("llm unavailable: %s", exc)
                return self._fallback(stem, raw_answer, user_id, persist,
                                      reason=f"模型调用失败: {exc}", attempts=attempt)

            payload = parse_json_loose(text)
            if payload is None:
                prompt = base_prompt + CORRECTION_TEMPLATE.format(errors="输出不是合法 JSON")
                continue

            result, errors = coerce(payload, self.kp_ids, self.settings.review_threshold)
            result.attempts = attempt
            result.model = self.settings.model

            if errors:
                prompt = base_prompt + CORRECTION_TEMPLATE.format(errors="；".join(errors))
                continue

            if result.out_of_scope:
                log.info("out of scope, skip persist: %s", stem[:30])
                return result

            if persist:
                result.mistake_id = self.repo.add_mistake(user_id, stem, raw_answer, result)
            return result

        return self._fallback(stem, raw_answer, user_id, persist,
                              reason=f"连续 {MAX_ATTEMPTS} 次输出不合法", attempts=MAX_ATTEMPTS)

    def _fallback(self, stem: str, raw_answer, user_id: str, persist: bool,
                  reason: str, attempts: int) -> ClassifyResult:
        kp_id, confidence, evidence = rule_fallback(stem, self.kps)
        result = ClassifyResult(
            kp_id=kp_id, qtype="unknown", difficulty=2, reason_tag="未分类",
            confidence=confidence, evidence=evidence, out_of_scope=False,
            need_review=True, degraded=True, attempts=attempts,
            model=self.settings.model, errors=[reason],
        )
        if persist:
            result.mistake_id = self.repo.add_mistake(
                user_id, stem, raw_answer, result, source="rule")
        return result

    # ---------- 人工复核 ----------

    def review_queue(self, user_id: str, limit: int = 50) -> list:
        return self.repo.list_mistakes(user_id, only_review=True, limit=limit)

    def confirm(self, mistake_id: int, kp_id: str) -> bool:
        if kp_id not in self.kp_ids:
            raise ValueError(f"未知知识点: {kp_id}")
        return self.repo.update_kp(mistake_id, kp_id, reviewer="manual")
