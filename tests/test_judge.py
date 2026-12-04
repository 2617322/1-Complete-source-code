"""判题逻辑测试：不需要大模型，也不需要网络。"""

import pytest

from app import sandbox
from app.judge import judge, normalize_output, normalize_text
from app.schemas import Submission

CODE_OK = (
    "#include <stdio.h>\n"
    "int main(void){long long s=0;int n;if(scanf(\"%d\",&n)!=1)return 1;"
    "for(int i=1;i<=n;i++)s+=i;printf(\"%lld\\n\",s);return 0;}\n"
)

needs_gcc = pytest.mark.skipif(not sandbox.has_compiler(), reason="未安装 C 编译器")


def test_normalize_text():
    assert normalize_text("  I++  ") == "i++"
    assert normalize_text("i++。") == "i++"
    assert normalize_text("a   b") == "a b"


def test_normalize_output():
    assert normalize_output("15 \r\n") == "15"
    assert normalize_output("1\n2\n\n") == "1\n2"
    assert normalize_output("1\r\n2\r\n") == "1\n2"


def test_choice_correct(choice_exercise):
    result = judge(choice_exercise, Submission(answer="a"))
    assert result.is_correct
    assert result.error_type == "none"
    assert result.score == 1.0
    assert result.correct_answer == "A"


def test_choice_wrong(choice_exercise):
    result = judge(choice_exercise, Submission(answer="B"))
    assert not result.is_correct
    assert result.error_type == "wrong_answer"
    assert result.score == 0.0


def test_fill_accepts_multiple_answers(fill_exercise):
    ok = judge(fill_exercise, Submission(answer=" I++ "))
    assert ok.is_correct

    ok2 = judge(fill_exercise, Submission(answer="++i"))
    assert ok2.is_correct

    bad = judge(fill_exercise, Submission(answer="i--"))
    assert not bad.is_correct


@needs_gcc
def test_code_all_cases_passed(code_exercise):
    result = judge(code_exercise, Submission(code=CODE_OK))
    assert result.is_correct
    assert result.score == 1.0
    assert len(result.cases) == 2


@needs_gcc
def test_code_wrong_output(code_exercise):
    bad = "#include <stdio.h>\nint main(void){printf(\"0\\n\");return 0;}\n"
    result = judge(code_exercise, Submission(code=bad))
    assert not result.is_correct
    assert result.error_type == "wrong_output"
    assert result.score == 0.0
    assert result.cases[0].expected == "15"


@needs_gcc
def test_code_compile_error(code_exercise):
    result = judge(code_exercise, Submission(code="int main(void){ retrun 0; }"))
    assert result.error_type == "compile_error"
    assert not result.is_correct


@needs_gcc
def test_code_runtime_error(code_exercise):
    bad = "int main(void){int a=0;return 1/a;}\n"
    result = judge(code_exercise, Submission(code=bad))
    assert result.error_type == "runtime_error"


@needs_gcc
def test_sandbox_timeout():
    run = sandbox.run_c("int main(void){while(1);}", timeout=0.6)
    assert run.status == "timeout"


@needs_gcc
def test_reference_self_check(code_exercise):
    from app.judge import check_reference

    ok, reason = check_reference(code_exercise)
    assert ok, reason
