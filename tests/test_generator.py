"""出题流水线测试：用 monkeypatch 假造模型输出，不消耗 token。"""

import copy
import json

import pytest

from app import generator
from app.schemas import GenerateRequest
from tests.fixtures_data import VALID_CHOICE, VALID_CODE


def _req(**kw) -> GenerateRequest:
    data = {"knowledge_point_id": "loop", "difficulty": 2}
    data.update(kw)
    return GenerateRequest(**data)


def test_success_first_try(monkeypatch):
    monkeypatch.setattr(generator.llm, "chat", lambda messages: json.dumps(VALID_CHOICE))
    ex, meta = generator.generate(_req())
    assert ex.type == "single_choice"
    assert ex.knowledge_point_id == "loop"
    assert meta["attempts"] == 1


def test_retry_after_invalid_answer(monkeypatch):
    bad = copy.deepcopy(VALID_CHOICE)
    bad["answer"] = "E"      # 不在选项里，应被 422 规则挡住
    calls = {"n": 0}

    def fake_chat(messages):
        calls["n"] += 1
        if calls["n"] == 1:
            return json.dumps(bad)
        return json.dumps(VALID_CHOICE)

    monkeypatch.setattr(generator.llm, "chat", fake_chat)
    ex, meta = generator.generate(_req())
    assert calls["n"] == 2
    assert meta["attempts"] == 2


def test_retry_after_markdown_wrapped_json(monkeypatch):
    wrapped = "```json\n" + json.dumps(VALID_CHOICE) + "\n```"
    monkeypatch.setattr(generator.llm, "chat", lambda messages: wrapped)
    ex, _ = generator.generate(_req())
    assert ex.answer == "A"


def test_gives_up_after_max_retries(monkeypatch):
    bad = copy.deepcopy(VALID_CHOICE)
    bad["explanation"] = "短"        # 解析过短，任何一次都过不了校验
    monkeypatch.setattr(generator.llm, "chat", lambda messages: json.dumps(bad))

    with pytest.raises(generator.GenerationError) as exc:
        generator.generate(_req())
    assert exc.value.attempts == 3       # 1 次 + 2 次重试
    assert exc.value.errors


def test_type_mismatch_is_rejected(monkeypatch):
    """要求单选，模型却给了编程题 —— 不能放行。"""
    monkeypatch.setattr(generator.llm, "chat", lambda messages: json.dumps(VALID_CODE))
    with pytest.raises(generator.GenerationError):
        generator.generate(_req(type="single_choice"))


def test_unknown_knowledge_point(monkeypatch):
    def boom(messages):
        raise AssertionError("不该调用模型")

    monkeypatch.setattr(generator.llm, "chat", boom)
    with pytest.raises(generator.GenerationError):
        generator.generate(_req(knowledge_point_id="not_exist"))
