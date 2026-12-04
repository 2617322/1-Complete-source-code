"""ExerciseResponse 结构的边界用例：每条非法输入都必须被挡住。"""

import copy

import pytest
from pydantic import ValidationError

from app.schemas import Exercise, ExercisePublic
from tests.fixtures_data import VALID_CHOICE


def _mutate(**changes) -> dict:
    data = copy.deepcopy(VALID_CHOICE)
    data.update(changes)
    return data


@pytest.mark.parametrize(
    "bad, reason",
    [
        ({k: v for k, v in VALID_CHOICE.items() if k != "stem"}, "缺少 stem"),
        (_mutate(difficulty=6), "难度越界"),
        (_mutate(difficulty=0), "难度越界"),
        (_mutate(stem="短"), "题干过短"),
        (_mutate(options=[{"key": "A", "text": "15"}]), "只有 1 个选项"),
        (_mutate(answer="E"), "答案不在选项里"),
        (
            _mutate(
                options=[
                    {"key": "A", "text": "1"},
                    {"key": "A", "text": "2"},
                ]
            ),
            "选项 key 重复",
        ),
        (
            _mutate(options=[{"key": "E", "text": "1"}], answer="E"),
            "选项 key 超出 A-D",
        ),
        (
            _mutate(
                test_cases=[{"stdin": "", "expected_stdout": "15"}]
            ),
            "单选题不应带测试用例",
        ),
        (
            _mutate(code_snippet="x", answer="A", explanation="对"),
            "解析过短",
        ),
    ],
)
def test_invalid_exercise_rejected(bad, reason):
    with pytest.raises(ValidationError):
        Exercise.model_validate(bad)


def test_valid_choice_passes():
    ex = Exercise.model_validate(VALID_CHOICE)
    assert ex.answer == "A"
    assert len(ex.options) == 4


def test_code_requires_test_cases():
    data = _mutate(type="code", options=[], test_cases=[], answer="int main(){return 0;}")
    data["test_cases"] = []
    with pytest.raises(ValidationError) as exc:
        Exercise.model_validate(data)
    assert "测试用例" in str(exc.value)


def test_public_view_hides_answer(choice_exercise):
    public = ExercisePublic.from_exercise(choice_exercise)
    payload = public.model_dump()
    assert "answer" not in payload
    assert "test_cases" not in payload
    assert payload["exercise_id"] == choice_exercise.exercise_id
