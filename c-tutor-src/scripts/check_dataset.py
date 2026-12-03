#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据集自检：结构、标注合法性、覆盖度。改完数据先跑这个，再跑评测。

    python scripts/check_dataset.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KP_FILE = ROOT / "data" / "knowledge_points.json"
GOLD_FILE = ROOT / "data" / "mistakes_labeled.jsonl"
OOS_FILE = ROOT / "data" / "out_of_scope.jsonl"

REQUIRED = ["id", "raw_stem", "gold_kp", "gold_qtype", "gold_reason", "difficulty", "hard"]
MIN_PER_KP = 3


def load_jsonl(path: Path) -> list:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    errors = []
    kps = json.loads(KP_FILE.read_text(encoding="utf-8"))["items"]
    kp_ids = [k["id"] for k in kps]

    if len(kps) != 18:
        errors.append("知识点数量为 " + str(len(kps)) + "，约定 18 个")
    if len(set(kp_ids)) != len(kp_ids):
        errors.append("知识点 id 重复")

    rows = load_jsonl(GOLD_FILE)
    seen_ids, seen_stem = set(), {}
    counts = Counter()
    for row in rows:
        rid = row.get("id", "?")
        for field in REQUIRED:
            if field not in row or row[field] in (None, ""):
                errors.append(rid + " 缺少字段 " + field)
        if rid in seen_ids:
            errors.append(rid + " id 重复")
        seen_ids.add(rid)
        if row.get("gold_kp") not in kp_ids:
            errors.append(rid + " gold_kp 非法：" + str(row.get("gold_kp")))
        stem = row.get("raw_stem", "")
        if stem in seen_stem:
            errors.append(rid + " 与 " + seen_stem[stem] + " 题干重复")
        seen_stem[stem] = rid
        counts[row.get("gold_kp")] += 1

    for kp in kp_ids:
        if counts[kp] < MIN_PER_KP:
            errors.append(kp + " 样本不足 " + str(MIN_PER_KP) + " 条（当前 " + str(counts[kp]) + "）")

    oos = load_jsonl(OOS_FILE)
    hard = sum(1 for r in rows if r.get("hard"))
    qtypes = Counter(r.get("gold_qtype") for r in rows)

    print("知识点 " + str(len(kps)) + " 个 · 标注错题 " + str(len(rows)) + " 条 · 超纲样本 " + str(len(oos)) + " 条")
    print("难例 " + str(hard) + " 条（" + format(hard / len(rows), ".0%") + "）")
    print("题型分布 " + str(dict(qtypes)))
    print("")
    print("| 知识点 | 条数 |")
    print("| --- | --- |")
    for k in kps:
        print("| " + k["id"] + " " + k["name"] + " | " + str(counts[k["id"]]) + " |")

    if errors:
        print("")
        print("发现 " + str(len(errors)) + " 个问题：")
        for e in errors:
            print("  - " + e)
        sys.exit(1)
    print("")
    print("自检通过。")


if __name__ == "__main__":
    main()
