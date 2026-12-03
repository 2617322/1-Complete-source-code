#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令行试跑归类，不用起 Web 服务。

    python scripts/try_classify.py "for 循环多跑了一次" --save
    python scripts/try_classify.py "指针没初始化就赋值" --offline    # 无网络/无密钥时演示用
    python scripts/try_classify.py --review                         # 查看待复核队列
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import Settings                      # noqa: E402
from app.db.repository import Repository                 # noqa: E402
from app.services.classifier import Classifier, load_knowledge_points  # noqa: E402

# 离线演示用的假模型：只为让"没密钥也能走完整流程"成立，不代表真实效果
STUB_RULES = [
    ("指针", "C11"), ("数组", "C08"), ("字符串", "C10"), ("循环", "C05"),
    ("递归", "C17"), ("结构体", "C14"), ("文件", "C16"), ("malloc", "C15"),
    ("switch", "C04"), ("scanf", "C03"),
]


class StubLLM:
    """返回固定结构的假模型，用于离线演示与单元测试。"""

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


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser()
    parser.add_argument("stem", nargs="?", help="错题题干")
    parser.add_argument("--answer", default=None, help="学生当时的作答")
    parser.add_argument("--user", default="demo")
    parser.add_argument("--save", action="store_true", help="写入数据库")
    parser.add_argument("--offline", action="store_true", help="用假模型，不需要密钥")
    parser.add_argument("--review", action="store_true", help="打印待复核队列")
    args = parser.parse_args()

    settings = Settings.load(require_key=not args.offline)
    repo = Repository(settings.db_path)
    repo.sync_knowledge_points(load_knowledge_points())
    classifier = Classifier(settings=settings, repo=repo,
                            llm=StubLLM() if args.offline else None)

    if args.review:
        rows = classifier.review_queue(args.user)
        print(f"待复核 {len(rows)} 条")
        for row in rows:
            print(f"  #{row['id']} conf={row['confidence']:.2f} kp={row['kp_id']} | {row['raw_stem'][:40]}")
        return

    if not args.stem:
        parser.error("请给一个题干，或用 --review")

    result = classifier.classify(args.stem, args.answer, user_id=args.user, persist=args.save)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))

    if result.out_of_scope:
        print("→ 判定为非 C 语言内容，未入库。前端应提示用户换题。")
    elif result.need_review:
        print("→ 已进入人工复核队列（置信度低或落到了兜底知识点 C18）。")
    if result.degraded:
        print("→ 模型不可用，本次为关键词兜底结果。")


if __name__ == "__main__":
    main()