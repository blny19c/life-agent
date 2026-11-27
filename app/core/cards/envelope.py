"""卡片统一信封与 Schema。

卡片是前后端契约：每种卡片的 JSON Schema 落在 core/cards/schemas/*.json，
docs/schemas/ 有同名说明文档。工具产出的 payload 必须符合对应 Schema。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"

CARD_TYPES = ("weather", "outfit", "recipe", "restaurant", "itinerary",
              "mall", "attraction")


def envelope(card_type: str, payload: dict, data_source: str = "mock") -> dict:
    """统一信封。data_source: mock | real | degraded。"""
    if card_type not in CARD_TYPES:
        raise ValueError(f"未知卡片类型：{card_type}")
    return {
        "type": card_type,
        "schema_version": "1.0",
        "data_source": data_source,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "payload": payload,
    }


def load_schema(card_type: str) -> dict:
    """契约单一事实源；测试与文档工具用它核对。"""
    return json.loads((SCHEMA_DIR / f"{card_type}.json").read_text(encoding="utf-8"))


def validate_payload(card_type: str, payload: dict) -> list[str]:
    """轻量校验（不引 jsonschema 依赖）：必填字段存在性检查。"""
    errors = []
    schema = load_schema(card_type)
    for field, spec in schema.get("required_payload_fields", {}).items():
        if field not in payload:
            errors.append(f"缺少必填字段 {field}")
        elif spec.get("type") == "list" and not isinstance(payload[field], list):
            errors.append(f"字段 {field} 应为列表")
        elif spec.get("type") == "dict" and not isinstance(payload[field], dict):
            errors.append(f"字段 {field} 应为对象")
    return errors
