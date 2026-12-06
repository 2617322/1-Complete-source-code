"""前端后端地址解析测试（Docker / 本地两套环境变量）。"""

from frontend.common import resolve_api_base


def test_backend_url_takes_precedence(monkeypatch):
    monkeypatch.setenv("BACKEND_URL", "http://backend:8000/")
    monkeypatch.setenv("C_TUTOR_API_BASE", "http://127.0.0.1:8000")
    assert resolve_api_base() == "http://backend:8000"


def test_c_tutor_api_base_still_supported(monkeypatch):
    monkeypatch.delenv("BACKEND_URL", raising=False)
    monkeypatch.setenv("C_TUTOR_API_BASE", "http://127.0.0.1:8010/")
    assert resolve_api_base() == "http://127.0.0.1:8010"


def test_local_default(monkeypatch):
    monkeypatch.delenv("BACKEND_URL", raising=False)
    monkeypatch.delenv("C_TUTOR_API_BASE", raising=False)
    assert resolve_api_base() == "http://127.0.0.1:8000"
