"""知识点目录（18 个 C01–C18，单一真相源）。

数据文件：``data/knowledge_points.json``（由 ``c-tutor-src/data`` 的 18 条主数据迁移而来）。
旧前端的 8 个英文 id 通过 ``LEGACY_ALIASES`` 兼容，新前端统一使用 C01–C18。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "knowledge_points.json"

REQUIRED_FIELDS = ("id", "name", "description", "common_errors")

# 旧版 8 个英文 id → 18 知识点。
LEGACY_ALIASES = {
    "var_type": "C01",
    "operator": "C02",
    "io": "C03",
    "branch": "C04",
    "loop": "C05",
    "array": "C08",
    "string": "C10",
    "function": "C06",
}


def _load() -> dict[str, dict[str, Any]]:
    if not DATA_FILE.exists():
        raise RuntimeError(f"知识点文件不存在：{DATA_FILE}")

    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    # 兼容两种格式：顶层数组，或 {"items": [...]}（B 模块原始格式）
    items = raw.get("items") if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not items:
        raise RuntimeError("知识点文件必须是非空 JSON 数组，或包含 items 数组")

    points: dict[str, dict[str, Any]] = {}
    for item in items:
        missing = [f for f in REQUIRED_FIELDS if f not in item]
        if missing:
            raise RuntimeError(f"知识点缺少字段 {missing}：{item}")
        if item["id"] in points:
            raise RuntimeError(f"知识点 id 重复：{item['id']}")
        points[item["id"]] = item
    return points


KNOWLEDGE_POINTS: dict[str, dict[str, Any]] = _load()


def normalize(kp_id: str | None) -> str:
    """把旧英文 id 统一成 C01–C18；未知值原样返回，交给调用方校验。"""
    value = (kp_id or "").strip()
    return LEGACY_ALIASES.get(value, value)


def get(kp_id: str) -> dict[str, Any] | None:
    return KNOWLEDGE_POINTS.get(normalize(kp_id))


def exists(kp_id: str) -> bool:
    return normalize(kp_id) in KNOWLEDGE_POINTS


def all_points() -> list[dict[str, Any]]:
    """按文件顺序返回，前端下拉框直接用。"""
    return list(KNOWLEDGE_POINTS.values())
