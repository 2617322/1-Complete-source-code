"""兼容入口：``uvicorn app.main:app``。

真正的统一应用在项目根目录的 ``main.py``。保留这个模块是为了让旧的
启动命令和测试仍然可用，但它不再单独创建第二个 FastAPI 实例。
"""

from main import app

__all__ = ["app"]
