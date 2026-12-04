#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""错题归类评测脚本。

用法：
    python scripts/eval_classify.py --engine rule          # 关键词基线，不调 API，秒出
    python scripts/eval_classify.py --engine llm           # 调大模型，需要 .env 里的密钥
    python scripts/eval_classify.py --engine llm --limit 10 --verbose

输出：
    控制台摘要 + docs/eval_report.md（可直接贴进答辩 PPT）
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.prompts import load_parts, render_prompt  # noqa: E402  提示词单一真相源
KP_FILE = ROOT / "data" / "knowledge_points.json"
GOLD_FILE = ROOT / "data" / "mistakes_labeled.jsonl"
OOS_FILE = ROOT / "data" / "out_of_scope.jsonl"
PROMPT_FILE = ROOT / "prompts" / "classify.md"
REPORT_FILE = ROOT / "docs" / "eval_report.md"

# Windows 控制台默认 GBK，先切 UTF-8，否则中文输出乱码
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_QTYPES = {"single_choice", "fill_blank", "output_prediction",
                "error_finding", "code_writing", "unknown"}
VALID_REASONS = {"概念不清", "语法不熟", "逻辑错", "粗心", "不会读题", "未分类"}


# ---------- 数据加载 ----------

def load_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_kps() -> list:
    return json.loads(KP_FILE.read_text(encoding="utf-8"))["items"]


def rule_classify(stem: str, kps: list) -> dict:
    """关键词基线。作用：证明大模型不是白加的——规则能到多少，模型必须更高。"""
    low = stem.lower()
    best_id, best_hits = "C18", 0
    for k in kps:
        hits = sum(1 for kw in k["keywords"] if kw.lower() in low)
        if hits > best_hits:
            best_id, best_hits = k["id"], hits
    return {"kp_id": best_id, "qtype": "unknown", "difficulty": 2,
            "reason_tag": "未分类", "confidence": min(0.9, 0.4 + 0.1 * best_hits),
            "evidence": "关键词命中 " + str(best_hits) + " 个", "out_of_scope": False}


def llm_classify(system: str, prompt: str) -> dict:
    """调 OpenAI 兼容接口；任何兼容 base_url 的服务都能直接换。"""
    import httpx

    base_url = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
    api_key = os.environ.get("LLM_API_KEY", "")
    model = os.environ.get("LLM_MODEL", "deepseek-chat")
    if not api_key:
        sys.exit("未设置 LLM_API_KEY。先 cp .env.example .env 并填密钥，或用 --engine rule。")

    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 400,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": prompt}],
    }
    last_err = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=60) as client:
                resp = client.post(base_url + "/chat/completions",
                                   headers={"Authorization": "Bearer " + api_key},
                                   json=payload)
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
            return json.loads(content)
        except Exception as exc:  # 网络抖动 / JSON 截断，重试三次
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    return {"kp_id": None, "confidence": 0.0, "qtype": "unknown",
            "reason_tag": "未分类", "evidence": "调用失败: " + str(last_err), "out_of_scope": False}


# ---------- 校验与指标 ----------

def validate(pred: dict, kp_ids: set) -> tuple:
    """结构 + 业务双重校验。非法预测按兜底处理，不让脏数据进统计。"""
    problems = []
    kp = pred.get("kp_id")
    if pred.get("out_of_scope"):
        pred["kp_id"] = None
    elif kp not in kp_ids:
        problems.append("非法 kp_id: " + str(kp))
        pred["kp_id"] = "C18"
        pred["confidence"] = min(float(pred.get("confidence") or 0), 0.5)
    if pred.get("qtype") not in VALID_QTYPES:
        problems.append("非法 qtype: " + str(pred.get("qtype")))
        pred["qtype"] = "unknown"
    if pred.get("reason_tag") not in VALID_REASONS:
        pred["reason_tag"] = "未分类"
    conf = pred.get("confidence")
    pred["confidence"] = 0.0 if not isinstance(conf, (int, float)) else max(0.0, min(1.0, float(conf)))
    return pred, problems


def prf(gold: list, pred: list, labels: list) -> dict:
    out = {}
    for lab in labels:
        tp = sum(1 for g, p in zip(gold, pred) if g == lab and p == lab)
        fp = sum(1 for g, p in zip(gold, pred) if g != lab and p == lab)
        fn = sum(1 for g, p in zip(gold, pred) if g == lab and p != lab)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        out[lab] = {"precision": prec, "recall": rec, "f1": f1, "support": tp + fn}
    return out


# ---------- 主流程 ----------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["rule", "llm"], default="rule")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 条，调试用")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--out", default=str(REPORT_FILE))
    args = ap.parse_args()

    kps = load_kps()
    kp_ids = set(k["id"] for k in kps)
    gold_rows = load_jsonl(GOLD_FILE)
    oos_rows = load_jsonl(OOS_FILE)
    if args.limit:
        gold_rows = gold_rows[: args.limit]
    if not gold_rows:
        sys.exit("没有标注数据，检查 data/mistakes_labeled.jsonl")

    system, _ = load_parts()

    golds, preds, details, invalid = [], [], [], []
    for row in gold_rows:
        if args.engine == "rule":
            pred = rule_classify(row["raw_stem"], kps)
        else:
            pred = llm_classify(system, render_prompt(row["raw_stem"], row.get("raw_answer"), kps)[1])
        pred, problems = validate(pred, kp_ids)
        invalid += problems
        golds.append(row["gold_kp"])
        preds.append(pred["kp_id"])
        details.append(dict(row, pred=pred["kp_id"], conf=pred["confidence"],
                            evidence=pred.get("evidence", ""),
                            ok=pred["kp_id"] == row["gold_kp"]))

    acc = sum(1 for g, p in zip(golds, preds) if g == p) / len(golds)
    metrics = prf(golds, preds, [k["id"] for k in kps])
    macro_f1 = sum(m["f1"] for m in metrics.values()) / len(metrics)
    pairs = Counter((g, p) for g, p in zip(golds, preds) if g != p).most_common(8)

    oos_acc = None
    if oos_rows and args.engine == "llm":
        hits = 0
        for row in oos_rows:
            pred = validate(llm_classify(system, render_prompt(row["raw_stem"], None, kps)[1]), kp_ids)[0]
            hits += 1 if pred.get("out_of_scope") else 0
        oos_acc = hits / len(oos_rows)

    # ---- 控制台摘要 ----
    print("引擎=" + args.engine + "  样本=" + str(len(golds))
          + "  准确率=" + format(acc, ".1%") + "  macro-F1=" + format(macro_f1, ".3f"))
    if invalid:
        print("非法输出 " + str(len(invalid)) + " 条：" + str(Counter(invalid).most_common(3)))
    for (g, p), n in pairs:
        print("  混淆 " + g + " -> " + p + "  共 " + str(n) + " 次")
    wrong = [d for d in details if not d["ok"]]
    print("错分 " + str(len(wrong)) + " 条" + ("" if args.verbose else "（--verbose 看明细）"))
    if args.verbose:
        for d in wrong:
            print("  [" + d["id"] + "] 标注=" + d["gold_kp"] + " 预测=" + str(d["pred"])
                  + " conf=" + format(d["conf"], ".2f") + " | " + d["raw_stem"][:40])

    # ---- 生成 Markdown 报告 ----
    fence = "```"
    lines = [
        "# 错题归类评测报告", "",
        "- 时间：" + time.strftime("%Y-%m-%d %H:%M"),
        "- 引擎：" + args.engine + ("（" + os.environ.get("LLM_MODEL", "deepseek-chat") + "）" if args.engine == "llm" else "（关键词基线）"),
        "- 样本：" + str(len(golds)) + " 条标注错题" + (" + " + str(len(oos_rows)) + " 条超纲样本" if oos_acc is not None else ""),
        "- **知识点准确率：" + format(acc, ".1%") + "　macro-F1：" + format(macro_f1, ".3f") + "**",
        "",
        "## 分知识点表现", "",
        "| 知识点 | Precision | Recall | F1 | 样本数 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for k in kps:
        m = metrics[k["id"]]
        lines.append("| " + k["id"] + " " + k["name"] + " | " + format(m["precision"], ".2f")
                     + " | " + format(m["recall"], ".2f") + " | " + format(m["f1"], ".2f")
                     + " | " + str(m["support"]) + " |")
    lines += ["", "## 主要混淆对", "", "| 标注 | 预测为 | 次数 |", "| --- | --- | --- |"]
    if pairs:
        for (g, p), n in pairs:
            lines.append("| " + g + " | " + p + " | " + str(n) + " |")
    else:
        lines.append("| 无 | - | 0 |")

    lines += ["", "## 难例（hard=true）逐条", "",
              "| id | 标注 | 预测 | 置信度 | 题干 |", "| --- | --- | --- | --- | --- |"]
    for d in details:
        if d.get("hard"):
            lines.append("| " + d["id"] + " | " + d["gold_kp"] + " | " + str(d["pred"])
                         + " | " + format(d["conf"], ".2f") + " | " + d["raw_stem"][:36] + " |")

    if oos_acc is not None:
        lines += ["", "## 超纲拒答", "",
                  "超纲样本识别准确率：**" + format(oos_acc, ".1%") + "**（" + str(len(oos_rows)) + " 条）"]
    if invalid:
        lines += ["", "## 非法输出", "", fence, "\n".join(sorted(set(invalid))), fence]

    lines += ["", "## 结论与下一步", "",
              "- 当前 " + format(acc, ".1%") + "；低于 80% 时优先补种子数据，而不是反复改提示词；",
              "- 混淆对就在上面那张表，每对补 5 条难例进评测集，再跑一轮；",
              "- 数字必须可复现：temperature=0、同一份标注集、同一版本提示词。"]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("报告已写入 " + str(out))


if __name__ == "__main__":
    main()