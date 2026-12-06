"""统一配置：环境变量优先，其次项目根目录的 ``.env``。

两个后端合并后共用这一份配置。所有路径都基于项目根目录解析，避免
"从不同目录启动就换一个数据库"的问题。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"


def _load_dotenv(path: Path = ENV_FILE) -> None:
    """极简 .env 解析：KEY=VALUE，忽略注释和空行，不覆盖已有环境变量。"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _as_bool(value: str, default: bool = False) -> bool:
    if not value:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_float(value: str, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: str, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_path(value: str, default: str) -> Path:
    raw = Path(value or default).expanduser()
    return raw if raw.is_absolute() else (ROOT / raw).resolve()


class ConfigError(RuntimeError):
    """配置缺失或非法。接口层会把这类错误转成 503。"""


@dataclass(frozen=True)
class Settings:
    # 任意 OpenAI 兼容服务：DeepSeek、通义、智谱、OpenAI、本地 vLLM 均可
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_timeout: float

    # 判题
    gcc_path: str
    judge_timeout: float
    compile_timeout: float

    # 出题失败时最多重试几次（不含第一次）
    gen_max_retries: int

    # 没有 Key 时是否允许离线兜底。仅在没有 Key 时生效。
    allow_rule_fallback: bool

    # 统一 SQLite 数据库
    db_path: Path

    # 分类器缓存 / 人工复核阈值
    cache_enabled: bool
    review_threshold: float


settings = Settings(
    llm_base_url=_env("LLM_BASE_URL") or "https://api.deepseek.com/v1",
    llm_api_key=_env("LLM_API_KEY"),
    llm_model=_env("LLM_MODEL") or "deepseek-chat",
    llm_timeout=_as_float(_env("LLM_TIMEOUT"), 60.0),
    gcc_path=_env("GCC_PATH", "gcc"),
    judge_timeout=_as_float(_env("JUDGE_TIMEOUT"), 2.0),
    compile_timeout=_as_float(_env("COMPILE_TIMEOUT"), 15.0),
    gen_max_retries=_as_int(_env("GEN_MAX_RETRIES"), 2),
    allow_rule_fallback=_as_bool(_env("ALLOW_RULE_FALLBACK"), True),
    db_path=_as_path(
        _env("DATABASE_PATH") or _env("DB_PATH"),
        "data/c_tutor.db",
    ),
    cache_enabled=_as_bool(_env("LLM_CACHE"), True),
    review_threshold=_as_float(_env("REVIEW_THRESHOLD"), 0.6),
)


def llm_configured() -> bool:
    return bool(settings.llm_api_key)


def allow_rule_fallback() -> bool:
    """只有"允许兜底 + 没有 Key"时才进入离线模式。

    有 Key 时始终走真实模型；这样不会出现"配了 Key 却一直用假结果"的坑。
    """

    return settings.allow_rule_fallback and not llm_configured()


def offline_mode() -> bool:
    return allow_rule_fallback()


def describe() -> dict:
    """不返回 Key 明文，只返回脱敏信息，方便前端提示 + 排查。"""
    return {
        "configured": llm_configured(),
        "offline_mode": offline_mode(),
        "allow_rule_fallback": settings.allow_rule_fallback,
        "model": settings.llm_model,
        "base_url": settings.llm_base_url,
        "database": str(settings.db_path),
        "env_file": str(ENV_FILE),
        "gcc_path": settings.gcc_path,
    }


def get_llm_api_key() -> str:
    return settings.llm_api_key


def get_llm_base_url() -> str:
    return settings.llm_base_url


def get_llm_model() -> str:
    return settings.llm_model


def get_llm_timeout() -> float:
    return settings.llm_timeout


def missing_key_message() -> str:
    return (
        "未配置 LLM_API_KEY：请在项目根目录的 .env 中填写，"
        "或设置 ALLOW_RULE_FALLBACK=true 使用离线演示模式。"
    )


def ensure_llm_ready() -> None:
    if not llm_configured():
        raise ConfigError(missing_key_message())
