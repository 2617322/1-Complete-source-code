# -*- coding: utf-8 -*-
"""配置层：只从环境变量读取，缺失就在启动时报错，不要等到第一次请求才 500。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data" / "c_tutor.db"


class ConfigError(RuntimeError):
    """配置缺失或非法。启动阶段抛出，message 里必须写清怎么修。"""


def load_dotenv(path: Path | None = None) -> None:
    """极简 .env 解析：只为本地开发方便，生产环境请直接用真实环境变量。"""
    env_file = Path(path) if path else ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    model: str
    timeout: float
    db_path: Path
    cache_enabled: bool
    review_threshold: float

    @classmethod
    def load(cls, require_key: bool = True) -> "Settings":
        load_dotenv()
        key = os.environ.get("LLM_API_KEY", "").strip()
        if require_key and not key:
            raise ConfigError(
                "缺少环境变量 LLM_API_KEY。\n"
                "  本地：cp .env.example .env 后填入密钥\n"
                "  容器：docker compose 通过 env_file 注入\n"
                "  只想跑测试：Settings.load(require_key=False)"
            )
        return cls(
            api_key=key,
            base_url=os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/"),
            model=os.environ.get("LLM_MODEL", "deepseek-chat"),
            timeout=float(os.environ.get("LLM_TIMEOUT", "30")),
            db_path=Path(os.environ.get("DATABASE_PATH", str(DEFAULT_DB))),
            cache_enabled=os.environ.get("LLM_CACHE", "1") not in ("0", "false", "False"),
            review_threshold=float(os.environ.get("REVIEW_THRESHOLD", "0.6")),
        )


def get_settings(require_key: bool = True) -> Settings:
    return Settings.load(require_key=require_key)
