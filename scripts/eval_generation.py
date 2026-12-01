"""出题质量评测：连续生成 N 道题，统计成功率、耗时、重试次数与失败原因。

用途：
1. 换模型 / 改提示词后，用同一份脚本对比效果（而不是"感觉好像好点了"）。
2. 答辩时给出量化数据：成功率、首轮通过率、P95 延迟。

用法：
    python scripts/eval_generation.py --n 20
    python scripts/eval_generation.py --n 30 --kps loop,array --difficulty 2,3
    python scripts/eval_generation.py --n 20 --out eval_report.md

说明：
- 会真实调用模型（消耗 token）。没有 Key 时请先把 LLM_BASE_URL 指向 scripts/mock_llm_server.py。
- 失败不会中断，最后汇总；遇到网络/鉴权错误（LLMError）会立即停止并提示。
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import catalog  # noqa: E402
from app.config import settings  # noqa: E402
from app.generator import GenerationError, generate  # noqa: E402
from app.llm import LLMError  # noqa: E402
from app.schemas import GenerateRequest  # noqa: E402

TYPES = ["single_choice", "fill_blank", "code"]


def percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(ratio * (len(ordered) - 1)))))
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser(description="出题质量评测")
    parser.add_argument("--n", type=int, default=20, help="生成次数")
    parser.add_argument("--kps", default="", help="知识点 id，逗号分隔；默认全部")
    parser.add_argument("--difficulty", default="2,3,4", help="难度池，逗号分隔")
    parser.add_argument("--types", default="single_choice,fill_blank,code", help="题型池")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default="", help="输出 Markdown 报告路径")
    parser.add_argument("--json", default="", help="输出 JSON 明细路径")
    args = parser.parse_args()

    rng = random.Random(args.seed)

    if not settings.llm_api_key:
        print("[错误] 未配置 LLM_API_KEY。可以先把 LLM_BASE_URL 指向 mock 服务：")
        print("       python scripts/mock_llm_server.py --port 8130")
        print("       set LLM_BASE_URL=http://127.0.0.1:8130/v1 & set LLM_API_KEY=mock")
        return 2

    kp_ids = [x.strip() for x in args.kps.split(",") if x.strip()] or list(catalog.KNOWLEDGE_POINTS)
    unknown = [k for k in kp_ids if not catalog.exists(k)]
    if unknown:
        print(f"[错误] 未知知识点：{unknown}")
        return 2

    difficulties = [int(x) for x in args.difficulty.split(",") if x.strip()]
    types = [x.strip() for x in args.types.split(",") if x.strip()]
    for t in types:
        if t not in TYPES:
            print(f"[错误] 未知题型：{t}")
            return 2

    rows: list[dict] = []
    latencies: list[float] = []
    attempts_list: list[int] = []
    errors_counter: Counter[str] = Counter()
    first_try_ok = 0
    success = 0

    print(f"开始评测：{args.n} 次，模型 {settings.llm_model} @ {settings.llm_base_url}")
    for i in range(1, args.n + 1):
        kp_id = kp_ids[(i - 1) % len(kp_ids)]
        difficulty = rng.choice(difficulties)
        ex_type = rng.choice(types)
        req = GenerateRequest(knowledge_point_id=kp_id, difficulty=difficulty, type=ex_type)

        started = time.perf_counter()
        try:
            exercise, meta = generate(req)
            elapsed = (time.perf_counter() - started) * 1000
            success += 1
            latencies.append(elapsed)
            attempts_list.append(meta["attempts"])
            if meta["attempts"] == 1:
                first_try_ok += 1
            rows.append(
                {
                    "index": i,
                    "kp": kp_id,
                    "difficulty": difficulty,
                    "type": ex_type,
                    "ok": True,
                    "attempts": meta["attempts"],
                    "ms": round(elapsed, 1),
                    "exercise_id": exercise.exercise_id,
                    "warnings": meta.get("warnings", []),
                }
            )
            print(f"  [{i:02d}/{args.n}] ok   {kp_id:<10} {ex_type:<13} 尝试{meta['attempts']} {elapsed:6.0f}ms")
        except GenerationError as exc:
            elapsed = (time.perf_counter() - started) * 1000
            latencies.append(elapsed)
            for msg in exc.errors:
                errors_counter[msg.split(":")[-1].strip()[:40]] += 1
            rows.append(
                {
                    "index": i,
                    "kp": kp_id,
                    "difficulty": difficulty,
                    "type": ex_type,
                    "ok": False,
                    "attempts": exc.attempts,
                    "ms": round(elapsed, 1),
                    "errors": exc.errors,
                }
            )
            print(f"  [{i:02d}/{args.n}] FAIL {kp_id:<10} {ex_type:<13} {exc.errors[:1]}")
        except LLMError as exc:
            print(f"\n[中断] 模型不可用：{exc}")
            print("       检查 .env 的 LLM_BASE_URL / LLM_API_KEY，或先指向 mock 服务。")
            break

    total = len(rows)
    if total == 0:
        print("没有完成的样本")
        return 1

    rate = success / total
    report = [
        "# 出题质量评测报告",
        "",
        f"- 时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 模型：`{settings.llm_model}` @ `{settings.llm_base_url}`",
        f"- 样本：{total} 次生成（知识点 {len(kp_ids)} 个，难度 {difficulties}，题型 {types}）",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        f"| 总成功率 | {rate * 100:.1f}%（{success}/{total}） |",
        f"| 首轮通过率 | {(first_try_ok / total) * 100:.1f}%（{first_try_ok}/{total}） |",
        f"| 平均尝试次数 | {(sum(attempts_list) / len(attempts_list)):.2f} |",
        f"| 平均耗时 | {statistics.mean(latencies):.0f} ms |",
        f"| P95 耗时 | {percentile(latencies, 0.95):.0f} ms |",
        "",
        "## 失败原因 Top 5",
        "",
    ]
    if errors_counter:
        for reason, count in errors_counter.most_common(5):
            report.append(f"- `{reason}` × {count}")
    else:
        report.append("（无）")

    report += ["", "## 明细", "", "| # | 知识点 | 难度 | 题型 | 结果 | 尝试 | 耗时(ms) |", "|---|---|---|---|---|---|---|"]
    for row in rows:
        report.append(
            f"| {row['index']} | {row['kp']} | {row['difficulty']} | {row['type']} | "
            f"{'通过' if row['ok'] else '失败'} | {row['attempts']} | {row['ms']} |"
        )

    text = "\n".join(report) + "\n"
    print()
    print(text[:1200])

    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"报告已写入 {args.out}")
    if args.json:
        Path(args.json).write_text(
            json.dumps({"settings": {"model": settings.llm_model}, "rows": rows}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"明细已写入 {args.json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
