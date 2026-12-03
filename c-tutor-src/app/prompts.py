# -*- coding: utf-8 -*-
"""提示词加载与渲染。

单一真相源是 prompts/classify.md：改提示词只改那个文件，
运行时和评测脚本都从这里取，避免"评测用的 prompt 和线上不是一份"。
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPT_FILE = ROOT / "prompts" / "classify.md"
FENCE = chr(96) * 3


@lru_cache(maxsize=1)
def load_parts() -> tuple:
    """返回 (system, user_template)。缓存，避免每次请求读盘。"""
    text = PROMPT_FILE.read_text(encoding="utf-8")

    def section(title: str) -> str:
        body = text.split(title, 1)[1]
        start = body.find(FENCE)
        if start < 0:
            return body.strip()
        start = body.find("\n", start) + 1
        end = body.find(FENCE, start)
        return body[start:end].strip()

    return section("## 二、System"), section("## 三、User 模板")


def render_kp_block(kps: list) -> str:
    """一行一个知识点，必须带 description；只给名字模型分不清相近知识点。"""
    return "\n".join(f'{k["id"]} {k["name"]}：{k["description"]}' for k in kps)


def render_prompt(stem: str, answer: str | None, kps: list) -> str:
    system, template = load_parts()
    filled = (template
              .replace("{{ knowledge_points }}", render_kp_block(kps))
              .replace("{{ raw_stem }}", stem)
              .replace("{{ raw_answer }}", answer or "（未提供）"))
    return system, filled
