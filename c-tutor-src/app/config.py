"""全局配置：优先读环境变量，其次读项目根目录的 .env 文件。

队友接入时只需要改 .env，不用改代码。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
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


_load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    # 任意 OpenAI 兼容服务：DeepSeek、通义、智谱、OpenAI、本地 vLLM 均可
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "deepseek-chat")
    llm_timeout: float = float(os.getenv("LLM_TIMEOUT", "40"))

    # 判题
    gcc_path: str = os.getenv("GCC_PATH", "gcc")
    judge_timeout: float = float(os.getenv("JUDGE_TIMEOUT", "2"))
    compile_timeout: float = float(os.getenv("COMPILE_TIMEOUT", "15"))

    # 生成失败时最多重试几次（不含第一次）
    gen_max_retries: int = int(os.getenv("GEN_MAX_RETRIES", "2"))


settings = Settings()
class ConfigError(Exception):
    """配置错误"""
    pass
async def llm_configured():
    return False
def allow_rule_fallback():
    return True
