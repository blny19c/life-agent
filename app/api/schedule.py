"""日程 API：查询 / 手动新增 / 删除 / 导入（.ics / .csv / 纯文本粘贴）。"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Response, File, HTTPException, UploadFile
from pydantic import BaseModel

from ..config import get_config
from ..services import schedule_service

router = APIRouter(prefix="/api/schedule", tags=["schedule"])

IMPORT_SUFFIX = {".ics": "ics", ".csv": "csv", ".txt": "text"}


class ManualEvent(BaseModel):
    title: str
    starts_at: str            # ISO，或 "YYYY-MM-DDTHH:MM"
    ends_at: str | None = None
    location: str | None = None
    importance: int = 2


class TextImport(BaseModel):
    text: str                 # 纯文本粘贴，逐行解析


def _parse_dt(s: str) -> datetime:
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        raise HTTPException(422, f"时间格式不对：{s}（应为 YYYY-MM-DDTHH:MM）")


@router.get("")
def list_schedule(scope: str = "today"):
    cfg = get_config()
    today = date.today()
    if scope == "week":
        rows = schedule_service.list_week(today, cfg.user_id)
    else:
        rows = schedule_service.list_events(today, cfg.user_id)
    return {"scope": scope, "events": rows}


@router.post("")
def create_event(body: ManualEvent):
    row = schedule_service.add_event(
        title=body.title, starts_at=_parse_dt(body.starts_at),
        ends_at=_parse_dt(body.ends_at) if body.ends_at else None,
        location=body.location, importance=body.importance, source="manual")
    # A1 冲突检测：面板路径也返回重叠日程，前端二次确认
    return {"ok": True, "event": row, "conflicts": row.get("conflicts") or []}


@router.delete("/{event_id}")
def remove_event(event_id: int):
    if not schedule_service.delete_event(event_id):
        raise HTTPException(404, f"日程 {event_id} 不存在")
    return {"ok": True}


@router.post("/import/text")
async def import_text(body: TextImport):
    """纯文本粘贴导入（JSON {"text": ...}，逐行解析）。"""
    if not body.text.strip():
        raise HTTPException(422, "文本为空")
    events, errors = schedule_service.parse_text(body.text)
    n = schedule_service.import_events(events, source="text")
    return {"ok": True, "imported": n, "skipped": errors,
            "source": "text", "chars": len(body.text)}


@router.post("/import/file")
async def import_file(file: UploadFile = File(...)):
    """上传 .ics / .csv / .txt 导入。"""
    suffix = "." + (file.filename or "").rsplit(".", 1)[-1].lower()
    kind = IMPORT_SUFFIX.get(suffix)
    if kind is None:
        raise HTTPException(415, f"不支持的文件类型 {suffix}，支持 .ics / .csv / .txt")
    raw = await file.read()
    content = _decode(raw)
    events, errors = (schedule_service.parse_ics(content) if kind == "ics"
                      else schedule_service.parse_csv(content))
    n = schedule_service.import_events(events, source=kind)
    return {"ok": True, "imported": n, "skipped": errors,
            "source": kind, "chars": len(content)}


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise HTTPException(415, "无法识别文件编码（尝试过 UTF-8 / GBK）")


@router.get("/export.ics")
def export_ics():
    from ..services import schedule_service
    ics = schedule_service.export_ics()
    return Response(ics, media_type="text/calendar",
                    headers={"Content-Disposition":
                             "attachment; filename=life-agent.ics"})
