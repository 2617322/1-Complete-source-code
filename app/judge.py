"""判题逻辑：把"学生提交"变成"可解释的结果"。

三类题型三套规则，但输出结构统一（JudgeResult），
这样 A 的统计、B 的错题归类、D 的前端展示都只认一种数据。
"""

from __future__ import annotations

import re

from . import sandbox
from .schemas import CaseResult, Exercise, JudgeResult, Submission


def normalize_text(text: str) -> str:
    """填空/选择答案归一化：去首尾空白、压缩空格、忽略大小写、去掉中文标点。"""
    text = text.strip().casefold()
    text = re.sub(r"\s+", " ", text)
    return text.rstrip("。.;；,，")


def normalize_output(text: str) -> str:
    """程序输出归一化：统一换行、去掉每行行尾空格和末尾空行。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    lines = [line.rstrip() for line in text.split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def _result(
    ex: Exercise,
    *,
    is_correct: bool,
    score: float,
    error_type: str,
    message: str,
    cases: list[CaseResult] | None = None,
) -> JudgeResult:
    return JudgeResult(
        exercise_id=ex.exercise_id,
        knowledge_point_id=ex.knowledge_point_id,
        is_correct=is_correct,
        score=score,
        error_type=error_type,  # type: ignore[arg-type]
        message=message,
        cases=cases or [],
        explanation=ex.explanation,
        correct_answer=ex.answer,
    )


def judge(ex: Exercise, sub: Submission) -> JudgeResult:
    """统一入口。调用前请由接口层保证：该题型需要的字段不为空。"""
    if ex.type == "single_choice":
        return _judge_choice(ex, sub)
    if ex.type == "fill_blank":
        return _judge_fill(ex, sub)
    return _judge_code(ex, sub)


def _judge_choice(ex: Exercise, sub: Submission) -> JudgeResult:
    submitted = (sub.answer or "").strip().upper()
    correct = ex.answer.strip().upper()
    ok = submitted == correct
    return _result(
        ex,
        is_correct=ok,
        score=1.0 if ok else 0.0,
        error_type="none" if ok else "wrong_answer",
        message="回答正确" if ok else f"回答错误，正确答案是 {correct}",
    )


def _judge_fill(ex: Exercise, sub: Submission) -> JudgeResult:
    accepted = {normalize_text(a) for a in ex.answer.split("|") if a.strip()}
    submitted = normalize_text(sub.answer or "")
    ok = submitted in accepted
    return _result(
        ex,
        is_correct=ok,
        score=1.0 if ok else 0.0,
        error_type="none" if ok else "wrong_answer",
        message="回答正确" if ok else f"回答错误，参考答案：{ex.answer}",
    )


def _judge_code(ex: Exercise, sub: Submission) -> JudgeResult:
    code = sub.code or ""
    cases: list[CaseResult] = []
    passed = 0
    total = len(ex.test_cases)

    for idx, tc in enumerate(ex.test_cases, start=1):
        run = sandbox.run_c(code, tc.stdin)

        if run.status == "compile_error":
            cases.append(CaseResult(index=idx, passed=False, stderr=run.stderr))
            return _result(
                ex,
                is_correct=False,
                score=0.0,
                error_type="compile_error",
                message="编译失败，请检查语法",
                cases=cases,
            )

        if run.status == "timeout":
            cases.append(CaseResult(index=idx, passed=False, stderr=run.stderr))
            return _result(
                ex,
                is_correct=False,
                score=round(passed / total, 3),
                error_type="timeout",
                message=f"第 {idx} 个用例运行超时（可能是死循环）",
                cases=cases,
            )

        if run.status == "runtime_error":
            cases.append(CaseResult(index=idx, passed=False, stderr=run.stderr))
            return _result(
                ex,
                is_correct=False,
                score=round(passed / total, 3),
                error_type="runtime_error",
                message=f"第 {idx} 个用例运行时出错",
                cases=cases,
            )

        expected = normalize_output(tc.expected_stdout)
        actual = normalize_output(run.stdout)
        ok = expected == actual
        cases.append(
            CaseResult(
                index=idx,
                passed=ok,
                stdin=tc.stdin,
                expected=expected,
                actual=actual,
            )
        )
        if ok:
            passed += 1

    all_ok = passed == total
    return _result(
        ex,
        is_correct=all_ok,
        score=round(passed / total, 3),
        error_type="none" if all_ok else "wrong_output",
        message=(
            f"{total} 个用例全部通过"
            if all_ok
            else f"通过 {passed}/{total} 个用例，第 {next(c.index for c in cases if not c.passed)} 个输出不一致"
        ),
        cases=cases,
    )


def check_reference(ex: Exercise) -> tuple[bool, str]:
    """自检：用题目自带的参考答案跑一遍测试用例，验证题目自洽。

    返回 (是否通过, 失败原因)。只有编程题需要调用。
    """
    if ex.type != "code":
        return True, ""

    for idx, tc in enumerate(ex.test_cases, start=1):
        run = sandbox.run_c(ex.answer, tc.stdin)
        if run.status != "ok":
            return False, f"参考答案在第 {idx} 个用例上 {run.status}：{run.stderr[:200]}"
        if normalize_output(run.stdout) != normalize_output(tc.expected_stdout):
            return False, f"参考答案在第 {idx} 个用例上输出与 expected_stdout 不一致"
    return True, ""
