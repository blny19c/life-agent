"""M5 日程服务：CRUD + 三种导入解析（ics / CSV / 纯文本粘贴）。

解析只抽五个字段：标题、开始、结束、地点、是否需出行、重要程度(1-3)。
解析失败的行不进库，返回 errors 让前端/对话可读提示。
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from ..config import get_config
from ..models.db import get_session
from ..models.tables import ScheduleEvent

# ---------------------------------------------------------------- CRUD

def add_event(title: str, starts_at: datetime | None, ends_at: datetime | None = None,
              location: str | None = None, importance: int = 2,
              source: str = "manual", user_id: str | None = None,
              raw_text: str | None = None, repeat: str = "none") -> dict:
    """repeat: none | weekly（每周同一星期几同一时刻重复）。

    返回含 conflicts（时间重叠的既有日程），供工具/前端提示冲突。
    """
    user_id = user_id or get_config().user_id
    if ends_at is None and starts_at is not None:
        ends_at = starts_at + timedelta(hours=1)
    with get_session() as s:
        row = ScheduleEvent(user_id=user_id, title=title, starts_at=starts_at,
                            ends_at=ends_at, location=location,
                            needs_travel=bool(location),
                            importance=max(1, min(3, importance)),
                            source=source, raw_text=raw_text,
                            repeat=repeat if repeat in ("none", "weekly") else "none")
        s.add(row)
        s.commit()
        conflicts = detect_conflicts(row, user_id)
        return {"id": row.id, "title": row.title, "conflicts": conflicts}


def detect_conflicts(row: ScheduleEvent, user_id: str | None = None) -> list[dict]:
    """时间重叠的既有日程（不含自身与全日事件）。"""
    if row.starts_at is None or row.ends_at is None:
        return []
    user_id = user_id or get_config().user_id
    with get_session() as s:
        others = (s.query(ScheduleEvent)
                  .filter(ScheduleEvent.user_id == user_id,
                          ScheduleEvent.id != row.id,
                          ScheduleEvent.starts_at.isnot(None),
                          ScheduleEvent.ends_at.isnot(None))
                  .all())
    out = []
    for o in others:
        o_s, o_e = o.starts_at, o.ends_at
        # weekly 重复事件：把实例平移到与本事件同一星期几来比对
        if o.repeat == "weekly":
            shift_days = (row.starts_at.date() - o.starts_at.date()).days
            o_s = o.starts_at + timedelta(days=shift_days)
            o_e = (o.ends_at + timedelta(days=shift_days)) if o.ends_at else None
        if row.starts_at < o_e and o_s < row.ends_at:
            out.append({"id": o.id, "title": o.title,
                        "starts_at": o.starts_at.isoformat(timespec="minutes"),
                        "ends_at": o.ends_at.isoformat(timespec="minutes")})
    return out


def delete_event(event_id: int, user_id: str | None = None) -> bool:
    user_id = user_id or get_config().user_id
    with get_session() as s:
        row = (s.query(ScheduleEvent)
               .filter(ScheduleEvent.id == event_id, ScheduleEvent.user_id == user_id)
               .first())
        if row:
            s.delete(row)
            s.commit()
            return True
        return False


def list_events(day: date, user_id: str | None = None) -> list[dict]:
    user_id = user_id or get_config().user_id
    start = datetime.combine(day, datetime.min.time())
    end = start + timedelta(days=1)
    with get_session() as s:
        rows = (s.query(ScheduleEvent)
                .filter(ScheduleEvent.user_id == user_id)
                .order_by(ScheduleEvent.starts_at).all())
    out = []
    for r in rows:
        if r.repeat == "weekly" and r.starts_at:
            # 每周重复：把原实例平移到目标日的同一星期几（不早于首次创建日）
            target = start + timedelta(days=(r.starts_at.weekday() - start.weekday()) % 7)
            inst = datetime.combine(target.date(), r.starts_at.time())
            if inst < start or inst.date() < r.starts_at.date():
                continue
            d = _to_dict(r)
            d["starts_at"] = inst.isoformat(timespec="minutes")
            if r.ends_at:
                dur = r.ends_at - r.starts_at
                d["ends_at"] = (inst + dur).isoformat(timespec="minutes")
            d["repeated"] = True
            out.append(d)
        elif r.starts_at and start <= r.starts_at < end:
            out.append(_to_dict(r))
    out.sort(key=lambda d: d["starts_at"] or "")
    return out


def list_week(today: date, user_id: str | None = None) -> list[dict]:
    out = []
    for i in range(7):
        out.extend(list_events(today + timedelta(days=i), user_id))
    return out


def _to_dict(r: ScheduleEvent) -> dict:
    return {
        "id": r.id, "title": r.title,
        "starts_at": r.starts_at.isoformat(timespec="minutes") if r.starts_at else None,
        "ends_at": r.ends_at.isoformat(timespec="minutes") if r.ends_at else None,
        "location": r.location, "needs_travel": r.needs_travel,
        "importance": r.importance, "source": r.source,
    }


# ---------------------------------------------------------------- ics 解析

def parse_ics(content: str) -> tuple[list[dict], list[str]]:
    """极简 iCalendar 解析（VEVENT 块，不引第三方库）。返回 (events, errors)。"""
    events, errors = [], []
    now = datetime.now()

    def _dt(value: str, params: str) -> datetime | None:
        value = value.strip()
        try:
            if "VALUE=DATE" in params or (len(value) == 8 and value.isdigit()):
                return datetime.strptime(value[:8], "%Y%m%d")
            if value.endswith("Z"):
                return datetime.strptime(value, "%Y%m%dT%H%M%SZ") + timedelta(hours=8)
            return datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
        except ValueError:
            return None

    block: dict[str, str] = {}
    for lineno, raw in enumerate(content.splitlines(), 1):
        line = raw.strip()
        if line == "BEGIN:VEVENT":
            block = {}
            continue
        if line == "END:VEVENT":
            if not block:
                continue
            starts = _dt(block.get("DTSTART", ""), block.get("DTSTART_PARAMS", ""))
            if starts is None:
                errors.append(f"第 {lineno} 行附近：事件 {block.get('SUMMARY', '?')} 缺开始时间，已跳过")
                continue
            ends = _dt(block.get("DTEND", ""), block.get("DTEND_PARAMS", ""))
            events.append({
                "title": block.get("SUMMARY") or "（无标题）",
                "starts_at": starts,
                "ends_at": ends or starts + timedelta(hours=1),
                "location": block.get("LOCATION") or None,
                "importance": 2,
            })
            block = {}
            continue
        if ":" in line and not line.startswith(("BEGIN", "END")):
            name, value = line.split(":", 1)
            name_parts = name.split(";", 1)
            key = name_parts[0].upper()
            if key in ("SUMMARY", "LOCATION", "DTSTART", "DTEND"):
                block[key] = value
                if len(name_parts) > 1:
                    block[key + "_PARAMS"] = name_parts[1]
    if not events and not errors:
        errors.append("没有找到任何 VEVENT 事件块")
    return events, errors


# ---------------------------------------------------------------- CSV 解析

_CSV_HEADERS = {
    "title": ("标题", "事件", "事项", "title", "summary"),
    "start": ("开始", "开始时间", "start", "start_time", "开始时间(datetime)"),
    "end": ("结束", "结束时间", "end", "end_time"),
    "location": ("地点", "位置", "location", "address"),
    "importance": ("重要程度", "重要性", "importance", "priority"),
}


def parse_csv(content: str) -> tuple[list[dict], list[str]]:
    import csv as _csv
    import io

    events, errors = [], []
    lines = [l for l in content.replace("\r\n", "\n").replace("\r", "\n").split("\n") if l.strip()]
    if not lines:
        return [], ["文件为空"]
    reader = list(_csv.reader(io.StringIO("\n".join(lines))))
    header = [h.strip() for h in reader[0]]
    col = {}
    for field, names in _CSV_HEADERS.items():
        for i, h in enumerate(header):
            if h.lower() in [n.lower() for n in names]:
                col[field] = i
                break
    if "title" not in col or "start" not in col:
        return [], [f"CSV 表头需至少包含 标题 与 开始 列，实际是：{header}"]

    def _cell(row, field):
        i = col.get(field)
        return row[i].strip() if i is not None and i < len(row) else ""

    def _dt(text: str, lineno: int) -> datetime | None:
        text = text.strip()
        fmts = ("%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%Y-%m-%dT%H:%M",
                "%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S")
        for f in fmts:
            try:
                dt = datetime.strptime(text, f)
                if dt.year == 1900:
                    dt = dt.replace(year=date.today().year)
                return dt
            except ValueError:
                continue
        errors.append(f"第 {lineno} 行：无法识别时间 \"{text}\"，已跳过")
        return None

    for lineno, row in enumerate(reader[1:], 2):
        if not any(c.strip() for c in row):
            continue
        starts = _dt(_cell(row, "start"), lineno)
        if starts is None:
            continue
        ends = _dt(_cell(row, "end"), lineno) if _cell(row, "end") else None
        try:
            imp = int(_cell(row, "importance") or 2)
        except ValueError:
            imp = 2
        events.append({
            "title": _cell(row, "title") or "（无标题）",
            "starts_at": starts, "ends_at": ends,
            "location": _cell(row, "location") or None, "importance": imp,
        })
    return events, errors


# ---------------------------------------------------------------- 纯文本解析

_TIME_RANGE = re.compile(
    r"(?P<h1>\d{1,2})[:：点](?P<m1>\d{1,2})?\s*[-–—~至到]\s*"
    r"(?P<h2>\d{1,2})[:：点](?P<m2>\d{1,2})?")
_TIME_SINGLE = re.compile(r"(?P<h>\d{1,2})[:：点](?P<m>\d{1,2})?")
_DATE_PREFIX = re.compile(r"(?:(?P<today>今天|今日)|(?P<tmr>明天|明日)|(?P<dat>\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?|\d{1,2}[-/月]\d{1,2}日?))\s*")


def _time_min(h: int, m: int) -> int | None:
    if 0 <= h <= 23 and 0 <= m <= 59:
        return h * 60 + m
    return None


def _extract_location(line: str) -> tuple[str | None, str]:
    """从行里提地点，返回 (地点, 剩余文本)。策略：
    - 优先 '在' / '地点:' / '@'（明确地点标记）；
    - '去' 仅当不在句首时视为地点标记（'去健身房练背'整体是动作，不是地点）。
    """
    for marker in ("地点：", "地点:", "在", "@"):
        i = line.find(marker)
        if i >= 0 and i + len(marker) < len(line):
            rest = line[i + len(marker):]
            m = re.match(r"[\w\u4e00-\u9fffA-Za-z0-9（）()\-]+", rest)
            if m:
                loc = m.group(0)
                return loc, (line[:i] + rest[m.end():]).strip()
    i = line.find("去")
    if i > 0:  # 句首的"去"不算地点标记
        m = re.match(r"[\w\u4e00-\u9fffA-Za-z0-9（）()\-]+", line[i + 1:])
        if m:
            loc = m.group(0)
            return loc, (line[:i] + line[i + 1 + len(loc):]).strip()
    return None, line


def parse_text(text: str) -> tuple[list[dict], list[str]]:
    """逐行解析：'14:00-15:30 和客户开会 在会议室A' / '明天 9点 健身房练背'。"""
    events, errors = [], []
    for lineno, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        line = raw.strip().strip("-•· ")
        if not line:
            continue
        day = date.today()

        m = _DATE_PREFIX.search(line)
        if m and m.start() == 0:
            if m.group("tmr"):
                day += timedelta(days=1)
            elif m.group("dat"):
                ds = m.group("dat").replace("年", "-").replace("月", "-").replace("日", "")
                parts = [int(x) for x in re.split(r"[-/]", ds) if x]
                day = (date(parts[0], parts[1], parts[2]) if len(parts) == 3
                       else date(day.year, parts[0], parts[1]))
            line = line[m.end():].strip()

        start_min = end_min = None
        mr = _TIME_RANGE.search(line)
        if mr:
            start_min = _time_min(int(mr.group("h1")), int(mr.group("m1") or 0))
            end_min = _time_min(int(mr.group("h2")), int(mr.group("m2") or 0))
            if end_min is not None and start_min is not None and end_min <= start_min:
                end_min += 12 * 60
            line = (line[:mr.start()] + line[mr.end():]).strip()
        else:
            ms = _TIME_SINGLE.search(line)
            if ms:
                start_min = _time_min(int(ms.group("h")), int(ms.group("m") or 0))
                line = (line[:ms.start()] + line[ms.end():]).strip()
        if start_min is None:
            errors.append(f"第 {lineno} 行：没找到时间（如 14:00 或 下午3点），已跳过：{raw.strip()[:40]}")
            continue

        importance = 3 if re.search(r"重要|关键|客户", line) else 2
        loc, line = _extract_location(line)

        # 标题清理：压空白 → 去句首口语时间词 → 去'去/到/前往'动作前缀 → 去残留标点
        title = re.sub(r"\s{2,}", " ", line.strip())
        title = re.sub(r"^(今晚|今天|今日|明早|明天|明日|上午|中午|下午|傍晚|晚上|夜里)+",
                       "", title).strip()
        title = re.sub(r"^[去到前往]+", "", title).strip()
        title = re.sub(r"^[,，。;；:：\s]+|[,，。;；:：\s]+$", "", title) or "（无标题）"
        starts = datetime.combine(day, datetime.min.time()) + timedelta(minutes=start_min)
        ends = (datetime.combine(day, datetime.min.time()) + timedelta(minutes=end_min)
                if end_min is not None else None)
        events.append({"title": title, "starts_at": starts, "ends_at": ends,
                       "location": loc, "importance": importance})
    if not events and not errors:
        errors.append("没有解析到任何日程行")
    return events, errors


def import_events(events: list[dict], source: str,
                  user_id: str | None = None) -> int:
    n = 0
    for e in events:
        add_event(title=e["title"], starts_at=e["starts_at"], ends_at=e.get("ends_at"),
                  location=e.get("location"), importance=e.get("importance", 2),
                  source=source, user_id=user_id,
                  raw_text=e.get("raw_text"))
        n += 1
    return n


# ---------------------------------------------------------------- ics 导出

def export_ics(user_id: str | None = None, days: int = 60) -> str:
    """未来 days 天的事件导出为 VCALENDAR 文本（含每周重复展开）。"""
    user_id = user_id or get_config().user_id
    today = date.today()
    end = today + timedelta(days=days)
    events = [e for e in list_week(today, user_id)
              if e.get("starts_at") and e["starts_at"][:10] <= end.isoformat()]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//Life Agent//zh-CN//", "CALSCALE:GREGORIAN"]
    for e in events:
        start = datetime.fromisoformat(e["starts_at"])
        end_dt = datetime.fromisoformat(e["ends_at"]) if e.get("ends_at") else start + timedelta(hours=1)
        lines += [
            "BEGIN:VEVENT",
            f"UID:life-agent-{e['id']}-{start.strftime('%Y%m%d')}",
            f"DTSTART:{start.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{e['title']}",
        ]
        if e.get("location"):
            lines.append(f"LOCATION:{e['location']}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)
