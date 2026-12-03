"""调用任意 OpenAI 兼容接口（/chat/completions）。

不依赖 openai SDK，只用 httpx，方便换任何厂商，也方便你在答辩时讲清"请求到底发了什么"。
"""

from __future__ import annotations

import json

import httpx

from .config import settings


class LLMError(RuntimeError):
    """模型调用失败（网络、鉴权、返回格式）。"""


def strip_code_fence(text: str) -> str:
    """模型偶尔会加 ```json ... ```，这里去掉。"""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _request(messages: list[dict], use_json_mode: bool) -> str:
    if not settings.llm_api_key:
        raise LLMError("未配置 LLM_API_KEY，请在 .env 中填写")

    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": 0.2,
    }
    if use_json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        with httpx.Client(timeout=settings.llm_timeout) as client:
            resp = client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            )
    except httpx.HTTPError as exc:
        raise LLMError(f"请求模型失败：{exc}") from exc

    if resp.status_code == 400 and use_json_mode:
        # 有些兼容服务不支持 response_format，降级重试一次
        return _request(messages, use_json_mode=False)

    if resp.status_code != 200:
        raise LLMError(f"模型返回 {resp.status_code}：{resp.text[:300]}")

    try:
        data = resp.json()
        return data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError) as exc:
        raise LLMError(f"模型响应结构异常：{resp.text[:300]}") from exc


def chat(messages: list[dict]) -> str:
    """返回模型输出的原始文本（可能是带 ``` 的 JSON）。"""
    return _request(messages, use_json_mode=True)


def parse_json(text: str) -> dict:
    """把模型输出解析成 dict；失败抛 ValueError，由上层决定是否重试。"""
    cleaned = strip_code_fence(text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # 兜底：截取第一个 { 到最后一个 }
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("模型输出不是 JSON")
        data = json.loads(cleaned[start : end + 1])

    if not isinstance(data, dict):
        raise ValueError("模型输出的 JSON 顶层必须是对象")
    return data
