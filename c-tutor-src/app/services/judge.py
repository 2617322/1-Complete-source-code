# -*- coding: utf-8 -*-
"""判题：字符串精确匹配。不调用模型，保证每次演示结果一致。"""
from typing import Iterable, Optional


def _to_letter(answer: str, options: Optional[Iterable[str]] = None) -> str:
    """把 'A' / 'A. ...' / 完整选项文本统一归一化为字母 A/B/C/D。"""
    s = (answer or "").strip()
    if not s:
        return ""
    if s[0].upper() in "ABCD" and (len(s) == 1 or not s[1].isalpha() or s[1] == "."):
        return s[0].upper()
    if options:
        options = list(options)
        for i, opt in enumerate(options[:4]):
            if s == str(opt).strip():
                return "ABCD"[i]
    # 兜底取首字母
    return s[0].upper() if s[0].upper() in "ABCD" else ""


def judge_answer(user_answer: str,
                 correct_option: str,
                 options: Optional[Iterable[str]] = None) -> bool:
    """返回 True / False。字符串归一化后精确匹配。"""
    return _to_letter(user_answer, options) == _to_letter(correct_option, options)