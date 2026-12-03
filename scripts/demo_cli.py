"""命令行演示：不启动前端也能跑通「出题 → 判题」。

用法：
    python scripts/demo_cli.py --kp loop --difficulty 2
    python scripts/demo_cli.py --kp loop --difficulty 2 --answer A
    python scripts/demo_cli.py --kp loop --difficulty 3 --type code
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import store  # noqa: E402
from app.generator import GenerationError, generate  # noqa: E402
from app.judge import judge  # noqa: E402
from app.llm import LLMError  # noqa: E402
from app.schemas import ExercisePublic, GenerateRequest, Submission  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="C 语言助教：出题 / 判题演示")
    parser.add_argument("--kp", required=True, help="知识点 id，例如 loop、array")
    parser.add_argument("--difficulty", type=int, default=2, choices=range(1, 6))
    parser.add_argument("--type", default=None,
                        choices=["single_choice", "fill_blank", "code"])
    parser.add_argument("--answer", default=None, help="选择题答案或填空题内容")
    parser.add_argument("--code", default=None, help="编程题代码，传 @文件路径 可读文件")
    args = parser.parse_args()

    req = GenerateRequest(
        knowledge_point_id=args.kp,
        difficulty=args.difficulty,
        type=args.type,
    )

    try:
        exercise, meta = generate(req)
    except GenerationError as exc:
        print(f"[422] 生成失败：{exc.errors}")
        return 1
    except LLMError as exc:
        print(f"[502] 模型不可用：{exc}")
        return 2

    store.save_exercise(exercise, meta)
    print("=" * 60)
    print(json.dumps(ExercisePublic.from_exercise(exercise).model_dump(),
                     ensure_ascii=False, indent=2))
    print(f"（尝试次数 {meta['attempts']}，警告 {meta['warnings']}）")
    print("=" * 60)

    if args.answer is None and args.code is None:
        print("提示：加上 --answer 或 --code 可以继续判题")
        return 0

    code = args.code
    if code and code.startswith("@"):
        code = Path(code[1:]).read_text(encoding="utf-8")

    result = judge(exercise, Submission(answer=args.answer, code=code))
    print("判题结果：")
    print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
