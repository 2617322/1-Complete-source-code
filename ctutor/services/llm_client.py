# -*- coding: utf-8 -*-
"""LLM 调用封装：超时、重试、缓存、耗时统计。

只用标准库 urllib，评审 clone 下来无需 pip install 就能跑通；
换成 httpx / openai SDK 只需替换 _post 一个方法。
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import time
from contextlib import closing
import urllib.error
import urllib.request
from pathlib import Path

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """调用失败：网络、超时、HTTP 错误码、返回结构异常，统一成这一种。"""


class LLMCache:
    """按 (model, system, prompt) 哈希缓存原始返回。

    目的不是省钱，而是**可复现**：同一道题重跑评测结果必须一样。
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS llm_cache ("
                " key TEXT PRIMARY KEY, value TEXT NOT NULL, created_at TEXT NOT NULL)"
            )

    def _conn(self):
        return sqlite3.connect(str(self.db_path))

    @staticmethod
    def key(model: str, system: str, prompt: str) -> str:
        digest = hashlib.sha256()
        digest.update((model + "\x00" + system + "\x00" + prompt).encode("utf-8"))
        return digest.hexdigest()

    def get(self, key: str):
        with closing(self._conn()) as conn:
            row = conn.execute("SELECT value FROM llm_cache WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set(self, key: str, value: str) -> None:
        with closing(self._conn()) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO llm_cache (key, value, created_at) VALUES (?, ?, ?)",
                (key, value, time.strftime("%Y-%m-%dT%H:%M:%S")),
            )


class LLMClient:
    def __init__(self, settings, cache: LLMCache | None = None, max_retries: int = 3):
        self.settings = settings
        self.cache = cache
        self.max_retries = max_retries
        self.last_latency_ms = 0
        self.last_cached = False

    def call(self, system: str, prompt: str, temperature: float = 0.0) -> str:
        """返回模型回复的原始字符串（应为 JSON）。失败抛 LLMError。"""
        if not self.settings.api_key:
            # 不要在没有 Key 时发无效 HTTP 请求；让 Classifier 立即走规则兜底。
            raise LLMError("未配置 LLM_API_KEY，跳过模型调用")

        key = LLMCache.key(self.settings.model, system, prompt)
        if self.cache and self.settings.cache_enabled:
            hit = self.cache.get(key)
            if hit is not None:
                self.last_cached = True
                self.last_latency_ms = 0
                return hit

        last_error = None
        for attempt in range(1, self.max_retries + 1):
            started = time.time()
            try:
                text = self._post(system, prompt, temperature)
                self.last_latency_ms = int((time.time() - started) * 1000)
                self.last_cached = False
                if self.cache and self.settings.cache_enabled:
                    self.cache.set(key, text)
                log.info("llm ok model=%s latency_ms=%d attempt=%d",
                         self.settings.model, self.last_latency_ms, attempt)
                return text
            except LLMError as exc:
                last_error = exc
                log.warning("llm fail attempt=%d err=%s", attempt, exc)
                if attempt < self.max_retries:
                    time.sleep(1.5 * attempt)
        raise LLMError(f"重试 {self.max_retries} 次仍失败: {last_error}")

    def _post(self, system: str, prompt: str, temperature: float) -> str:
        payload = {
            "model": self.settings.model,
            "temperature": temperature,
            "max_tokens": 400,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt}],
        }
        request = urllib.request.Request(
            self.settings.base_url + "/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + self.settings.api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.settings.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore")[:200]
            raise LLMError(f"HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMError(f"网络错误: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise LLMError(f"响应不是合法 JSON: {exc}") from exc

        try:
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"响应结构异常: {str(body)[:200]}") from exc