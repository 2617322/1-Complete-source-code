"""A 模块配置适配层：复用项目统一的 ``app.config``。

保留 ``Settings`` 这个类名，是为了不改 B 模块内部的构造方式；实际值全部来自
根目录 `.env` 和 ``app.config.settings``，不会出现两套数据库路径。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.config import ConfigError, settings as app_settings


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
        if require_key and not app_settings.llm_api_key:
            raise ConfigError(
                "缺少环境变量 LLM_API_KEY。\n"
                "  本地：在项目根目录 .env 中填写密钥\n"
                "  离线演示：设置 ALLOW_RULE_FALLBACK=true 后重启\n"
                "  只想跑测试：Settings.load(require_key=False)"
            )
        return cls(
            api_key=app_settings.llm_api_key,
            base_url=app_settings.llm_base_url.rstrip("/"),
            model=app_settings.llm_model,
            timeout=app_settings.llm_timeout,
            db_path=Path(app_settings.db_path),
            cache_enabled=app_settings.cache_enabled,
            review_threshold=app_settings.review_threshold,
        )


def get_settings(require_key: bool = True) -> Settings:
    return Settings.load(require_key=require_key)
