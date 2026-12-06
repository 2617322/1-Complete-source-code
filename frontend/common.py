"""Streamlit 页面共用的 API 客户端、状态和展示工具。"""

from __future__ import annotations

import html
import os
from pathlib import Path
from typing import Any

import httpx
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
CSS_FILE = Path(__file__).with_name("style.css")


def resolve_api_base() -> str:
    """决定后端地址。

    Docker Compose 里前端和 backend 是两个容器，``127.0.0.1`` 会指向前端
    自己；因此优先读取 Compose 注入的 ``BACKEND_URL``（例如
    ``http://backend:8000``），再兼容本地启动脚本使用的
    ``C_TUTOR_API_BASE``，最后才回退到本机开发默认值。
    """
    for env_name in ("BACKEND_URL", "C_TUTOR_API_BASE"):
        value = os.getenv(env_name, "").strip()
        if value:
            return value.rstrip("/")
    return "http://127.0.0.1:8000"


API_BASE = resolve_api_base()


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def inject_css() -> None:
    """只注入颜色 / 字体 / 圆角 / 按钮样式，不改变 Streamlit 的 DOM 布局。"""
    if CSS_FILE.exists():
        st.markdown(f"<style>{CSS_FILE.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def _error_detail(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return response.text[:300]
    if isinstance(data, dict):
        detail = data.get("detail", data.get("message", data))
        if isinstance(detail, (dict, list)):
            return str(detail)
        return str(detail)
    return str(data)[:300]


def request(method: str, path: str, **kwargs: Any) -> Any:
    url = f"{API_BASE}{path}"
    try:
        with httpx.Client(timeout=90.0) as client:
            response = client.request(method, url, **kwargs)
    except httpx.RequestError as exc:
        raise ApiError(
            f"无法连接后端 {API_BASE}。\n"
            "本地请确认已运行 bash run.sh（或 run.bat）；"
            "Docker 请确认前端容器的 BACKEND_URL 指向 backend 服务"
            "（例如 http://backend:8000）。\n\n"
            f"{exc}"
        ) from exc

    if response.status_code >= 400:
        raise ApiError(
            f"后端返回 {response.status_code}：{_error_detail(response)}",
            status=response.status_code,
        )
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError as exc:
        raise ApiError("后端返回的不是 JSON，请检查后端日志。") from exc


def get(path: str, **kwargs: Any) -> Any:
    return request("GET", path, **kwargs)


def post(path: str, **kwargs: Any) -> Any:
    return request("POST", path, **kwargs)


def config_snapshot() -> dict:
    try:
        return get("/config")
    except ApiError:
        return {}


def is_offline(config: dict | None = None) -> bool:
    config = config if config is not None else config_snapshot()
    return bool(config.get("offline_mode"))


def knowledge_points() -> list[dict]:
    try:
        return get("/api/knowledge-points")
    except ApiError:
        return []


def kp_map() -> dict[str, dict]:
    return {item["id"]: item for item in knowledge_points()}


def kp_label(kp_id: str | None, points: dict[str, dict] | None = None) -> str:
    if not kp_id:
        return "未归类"
    points = points if points is not None else kp_map()
    item = points.get(kp_id)
    return f"{kp_id} · {item['name']}" if item else kp_id


def page_header(kicker: str, title: str, subtitle: str = "") -> None:
    st.caption(html.escape(kicker))
    st.title(title)
    if subtitle:
        st.write(subtitle)


def offline_banner(config: dict | None = None) -> None:
    config = config if config is not None else config_snapshot()
    if config.get("offline_mode"):
        st.info(
            "当前为**离线演示模式**：未配置 LLM_API_KEY，题目、归类和问答使用确定性占位内容。"
            " 在 `.env` 中填入 Key 后重启后端即可切换为真实模型。",
            icon="🧪",
        )


def show_api_error(exc: Exception) -> None:
    if isinstance(exc, ApiError):
        st.error(str(exc))
    else:
        st.error(f"操作失败：{type(exc).__name__}: {exc}")


def format_time(value: str | None) -> str:
    if not value:
        return "—"
    return value.replace("T", " ")[:16]
