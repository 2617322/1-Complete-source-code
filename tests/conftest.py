import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 测试必须使用临时库，并且关闭离线兜底，否则 monkeypatch 的模型不会被调用。
os.environ["DATABASE_PATH"] = str(Path(tempfile.gettempdir()) / "c_tutor_pytest.db")
os.environ["ALLOW_RULE_FALLBACK"] = "false"

from app import store  # noqa: E402
from app.schemas import Exercise  # noqa: E402
from tests.fixtures_data import VALID_CHOICE, VALID_CODE, VALID_FILL  # noqa: E402


@pytest.fixture(autouse=True)
def clean_store():
    store.reset()
    yield
    store.reset()


@pytest.fixture
def choice_exercise() -> Exercise:
    return Exercise.model_validate(VALID_CHOICE)


@pytest.fixture
def code_exercise() -> Exercise:
    return Exercise.model_validate(VALID_CODE)


@pytest.fixture
def fill_exercise() -> Exercise:
    return Exercise.model_validate(VALID_FILL)
