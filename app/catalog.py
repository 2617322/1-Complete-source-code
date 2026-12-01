"""知识点目录（B 的交付物）。

B 只需要维护 data/knowledge_points.json，字段：
    id            英文短标识，全项目通用（错题归类、统计都靠它）
    name          中文名
    description   一句话说明考什么
    common_errors 该知识点最常见的错误（出题提示词会用到，决定干扰项质量）

这里只做加载与索引，不做业务逻辑。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "knowledge_points.json"

REQUIRED_FIELDS = ("id", "name", "description", "common_errors")


def _load() -> dict[str, dict[str, Any]]:
    if not DATA_FILE.exists():
        raise RuntimeError(f"知识点文件不存在：{DATA_FILE}")

    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise RuntimeError("知识点文件必须是非空 JSON 数组")

    points: dict[str, dict[str, Any]] = {}
    for item in raw:
        missing = [f for f in REQUIRED_FIELDS if f not in item]
        if missing:
            raise RuntimeError(f"知识点缺少字段 {missing}：{item}")
        if item["id"] in points:
            raise RuntimeError(f"知识点 id 重复：{item['id']}")
        points[item["id"]] = item
    return points


KNOWLEDGE_POINTS: dict[str, dict[str, Any]] = _load()


def get(kp_id: str) -> dict[str, Any] | None:
    return KNOWLEDGE_POINTS.get(kp_id)


def exists(kp_id: str) -> bool:
    return kp_id in KNOWLEDGE_POINTS


def all_points() -> list[dict[str, Any]]:
    """按文件顺序返回，前端下拉框直接用。"""
    return list(KNOWLEDGE_POINTS.values())
