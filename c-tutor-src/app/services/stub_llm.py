# -*- coding: utf-8 -*-
"""离线假模型：让"没有密钥 / 断网"也能走完整流程。

它只按关键词猜一个知识点，**不代表真实效果**，只用于演示与测试。
线上永远走 LLMClient，只有 LLM_API_KEY 缺失时才由调用方显式选择它。
"""
from __future__ import annotations

import json

STUB_RULES = [
    ("指针", "C11"), ("数组", "C08"), ("字符串", "C10"), ("循环", "C05"),
    ("递归", "C17"), ("结构体", "C14"), ("文件", "C16"), ("malloc", "C15"),
    ("switch", "C04"), ("scanf", "C03"), ("函数", "C06"),
]


class StubLLM:
    def __init__(self):
        self.last_latency_ms = 0
        self.last_cached = False

    def call(self, system: str, prompt: str, temperature: float = 0.0) -> str:
        # 只在学生输入里匹配：prompt 前半段是整个知识点清单，直接搜会误命中
        start = prompt.find("<student_input>")
        end = prompt.find("</student_input>")
        stem = prompt[start + len("<student_input>"):end] if 0 <= start < end else prompt
        kp_id = "C18"
        for word, candidate in STUB_RULES:
            if word in stem:
                kp_id = candidate
                break
        return json.dumps({
            "kp_id": kp_id, "qtype": "error_finding", "difficulty": 2,
            "reason_tag": "概念不清", "confidence": 0.8,
            "evidence": "离线演示：关键词匹配", "out_of_scope": False,
        }, ensure_ascii=False)
