"""周边商户（地图）Provider 接口与实现。

归一化输出（与 fixtures/restaurants.json 同构，另加运行时字段）：
[{id, name, cuisine, tags, distance_m, rating, avg_price, open_status,
  open_status_text, hours_text, delivery, address, ...}]

open_status 三态：open（营业中）/ closing_soon（打烊前 30 分钟内）/ closed（已打烊或未开门）。
营业状态判定 open_status_of() 是纯函数，mock/real 共用、可单测。
"""
from __future__ import annotations

from datetime import datetime

from ..base import BaseProvider, ProviderError, ProviderNotConfigured

CLOSING_SOON_MIN = 30


def _hm_to_min(hm: str) -> int:
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def open_status_of(hours: list[list[int]], now_min: int,
                   closing_soon_min: int = CLOSING_SOON_MIN) -> str:
    """判定营业状态（纯函数）。

    hours: [[start_min, end_min], ...]，分钟制（0=00:00）。跨午夜支持两种编码
    （mock 与真实数据源归一化时都可能遇到）：
    - end > 1440：如 [660, 1560] = 11:00–次日02:00；
    - end <= start：如 [1140, 360] = 19:00–次日06:00。
    每段是连续营业区间，多段之间是闭店间隙（午休闭店）。
    closing_soon：距打烊不足 closing_soon_min 分钟。
    """
    for seg in hours:
        s, e = seg
        if e > 1440 or e <= s:  # 跨午夜段
            e2 = e % 1440
            if now_min >= s:
                left = 1440 - now_min + e2
            elif now_min < e2:
                left = e2 - now_min
            else:
                continue
        else:                    # 常规区间
            if s <= now_min < e:
                left = e - now_min
            else:
                continue
        return "closing_soon" if left < closing_soon_min else "open"
    return "closed"


def hours_text(hours: list[list[int]]) -> str:
    """分钟区间 → 人类可读，如 '11:00–02:00(+1)'（+1 表示次日）。"""
    def fmt(m: int) -> str:
        m %= 1440
        return f"{m // 60:02d}:{m % 60:02d}"
    parts = []
    for s, e in hours:
        cross = e > 1440 or e <= s
        end = fmt(e) + ("(+1)" if cross else "")
        parts.append(f"{fmt(s)}–{end}")
    return " / ".join(parts)


class PlacesProviderBase(BaseProvider):
    vendor = "abstract"

    async def search_restaurants(self, city: str, cuisine: str | None = None,
                                 limit: int = 8) -> list[dict]:
        """返回按距离排序的商户列表（含 open_status 运行时字段）。"""
        raise NotImplementedError


class MockPlacesProvider(PlacesProviderBase):
    """mock 实现：读 fixtures/restaurants.json，按 10 分钟缓存。"""

    vendor = "mock"

    async def search_restaurants(self, city: str, cuisine: str | None = None,
                                 limit: int = 8) -> list[dict]:
        from datetime import datetime
        ttl = int(self.cfg.get("providers.places.cache_ttl_s", 600))
        key = f"places:{city}:{cuisine or '*'}"
        cached = self.cache_get(key)
        if cached is None:
            fixture = self.load_fixture(self.cfg, "restaurants.json")
            cached = fixture["restaurants"]
            self.cache_put(key, cached, ttl)
        now_min = datetime.now().hour * 60 + datetime.now().minute
        out = []
        for r in cached:
            r = dict(r)
            hours = r.pop("hours")
            status = open_status_of(hours, now_min)
            r["open_status"] = status
            r["open_status_text"] = {"open": "营业中",
                                     "closing_soon": "即将打烊",
                                     "closed": "已打烊/未开门"}[status]
            r["hours_text"] = hours_text(hours)
            r["_now_min"] = now_min
            out.append(r)
        out.sort(key=lambda x: x["distance_m"])
        if cuisine:
            kw = cuisine.lower()
            out = [r for r in out
                   if kw in r["cuisine"].lower() or any(kw in t for t in r["tags"])]
        return out[:limit]


class RealPlacesProvider(PlacesProviderBase):
    """高德地图周边搜索实现（个人认证：地理编码 5000/天，周边搜索 100/天）。

    配置：providers.places.real.vendor = "amap"
          providers.places.real.api_key_env = "LIFE_AGENT_AMAP_KEY"
          user.home_location = "lng,lat"（可选；留空用城市中心）
    注册：https://lbs.amap.com → 创建应用 → 添加 Key（Web服务）→ 实名认证
    说明：高德 POI 普遍无结构化营业时间——能解析出时段的用 open_status_of 判定，
          解析不到的标 unknown（"营业时间未知"），UI 灰点显示，不冒充已知。
    """

    vendor = "amap"
    _API = "https://restapi.amap.com/v3"   # v3 + extensions=all 才有深度数据；v5 的 biz_ext 已被清空

    def _key(self) -> str:
        import os
        env_name = self.cfg.get("providers.places.real.api_key_env",
                                "LIFE_AGENT_AMAP_KEY")
        key = os.environ.get(env_name, "").strip()
        if not key:
            raise ProviderNotConfigured(
                f"高德 Key 未配置：请在 .env 里设置 {env_name}=<你的Key> "
                "（lbs.amap.com 创建 Web 服务 Key，完成个人认证）。")
        return key

    def _center(self, city: str) -> str:
        """检索圆心：用户档案的精确定位坐标优先，其次全局 home，最后城市中心。

        多用户：坐标来自各用户自己的档案（定位功能写入），按 user_id 隔离。
        """
        try:
            from ....services.profile_service import get_user_coords
            coords = get_user_coords(self.cfg.user_id)
            if coords:
                return coords
        except Exception:  # noqa: BLE001
            pass
        home = (self.cfg.get("user.home_location") or "").strip()
        if home:
            return home
        cache_key = f"amap:geocode:{city}"
        cached = self.cache_get(cache_key)
        if cached:
            return cached
        import httpx
        r = httpx.get(f"{self._API}/geocode/geo",
                      params={"key": self._key(), "address": city}, timeout=15)
        data = r.json()
        geos = (data.get("geocodes") or [])
        if data.get("status") != "1" or not geos:
            raise ProviderError(f"高德地理编码查不到「{city}」中心坐标"
                                f"（infocode={data.get('infocode')}）")
        location = geos[0]["location"]
        self.cache_put(cache_key, location, 7 * 24 * 3600)
        return location

    @staticmethod
    def _open_status(biz_ext: dict) -> tuple[str, str]:
        """从高德深度信息尽力解析营业时间；失败标 unknown，不猜。"""
        raw = (biz_ext.get("opentime2") or biz_ext.get("opentime") or "").strip()
        if not raw:
            return "unknown", "营业时间未知"
        import re
        m = re.search(r"(\d{1,2})[:：](\d{2})\s*[-–—~至]\s*(\d{1,2})[:：](\d{2})", raw)
        if not m:
            return "unknown", "营业时间未知"
        s = int(m.group(1)) * 60 + int(m.group(2))
        e = int(m.group(3)) * 60 + int(m.group(4))
        status = open_status_of([[s, e]], datetime.now().hour * 60 + datetime.now().minute)
        return status, {"open": "营业中", "closing_soon": "即将打烊",
                        "closed": "已打烊"}.get(status, status)

    async def search_restaurants(self, city: str, cuisine: str | None = None,
                                 limit: int = 8) -> list[dict]:
        import httpx
        from datetime import datetime
        ttl = int(self.cfg.get("providers.places.cache_ttl_s", 600))
        kw = cuisine or "美食"
        cache_key = f"amap:around:{city}:{kw}"
        cached = self.cache_get(cache_key)
        if cached is not None:
            return cached[:limit]

        # v3 + extensions=all：深度数据（评分/人均/营业时间）只在 v3 保留，
        # v5 的 biz_ext 已被高德清空（2026-11 实测）
        r = httpx.get(f"{self._API}/place/around",
                      params={"key": self._key(),
                              "location": self._center(city),
                              "keywords": kw, "types": "050000",
                              "radius": 3000, "offset": 10, "page": 1,
                              "extensions": "all"},
                      timeout=15)
        data = r.json()
        if data.get("status") != "1":
            infocode = data.get("infocode", "")
            hint = ("（infocode=10044/10021 通常是日配额用尽或 Key 无权限）"
                    if infocode in ("10044", "10021") else "")
            raise ProviderError(f"高德周边搜索失败：{data.get('info')}{hint}")
        pois = data.get("pois") or []
        rows = self._map_rows(pois, kw, city, limit)
        self.cache_put(cache_key, rows, ttl)
        return rows[:limit]

    async def search_pois_multi(self, city: str, queries: list[dict],
                                limit: int = 8) -> list[dict]:
        """组合检索（0.7.1）：多组 (types, keywords) 并发查询 + 高德全城关键字路 + 腾讯双源。

        queries: [{"types": "060100", "keywords": "购物中心"}, ...]
        合并去重（POI id / 名称+距离），加权排序：有评分优先 → 评分高优先 → 距离近优先。
        腾讯位置服务（LIFE_AGENT_TENCENT_MAP_KEY）未配置时优雅降级为仅高德。
        每次调用消耗配额 = len(queries)（高德）+ 1（全城路）+ 1（腾讯，若配置）。
        """
        import asyncio
        import httpx

        async def _amap_around(q):
            try:
                return await self.search_pois(city, q["types"], q["keywords"],
                                              limit=10)
            except ProviderError:
                return []

        async def _amap_text():
            try:
                return await self._amap_text_search(city, queries[0]["keywords"], limit=10)
            except ProviderError:
                return []

        async def _tencent():
            kw = queries[0]["keywords"]
            return await self._tencent_pois(city, kw, limit=10)

        amap_task_types = [{"types": q["types"], "keywords": q["keywords"]} for q in queries]
        results = await asyncio.gather(
            *[(_amap_around(q) if q.get("types") else _amap_text()) for q in queries],
            _amap_text(), _tencent(),
            return_exceptions=True)
        merged: dict[str, dict] = {}
        for batch in results:
            if isinstance(batch, BaseException) or not batch:
                continue
            for row in batch:
                key = row.get("id") or f"{row.get('name')}@{row.get('distance_m')}"
                if key in merged:
                    # 同名合并：保留信息更全的一条（有评分/营业时间的优先）
                    old = merged[key]
                    if (row.get("rating", 0) > old.get("rating", 0)
                            or old.get("hours_text") == "数据源未提供"):
                        merged[key] = {**old, **{k: v for k, v in row.items()
                                                 if v not in (0, "", None, "数据源未提供")}}
                else:
                    merged[key] = row
        out = list(merged.values())
        out.sort(key=lambda r: (r.get("rating", 0) == 0,
                                -r.get("rating", 0), r.get("distance_m", 0)))
        return out[:limit]

    async def _amap_text_search(self, city: str, keywords: str,
                                limit: int = 10) -> list[dict]:
        """v3 place/text 全城关键字路（不限 3km 半径），POI 无 distance 字段。"""
        import httpx
        kw = keywords or ""
        cache_key = f"amap:text:{city}:{kw}"
        cached = self.cache_get(cache_key)
        if cached is not None:
            return cached[:limit]
        r = httpx.get(f"{self._API}/place/text",
                      params={"key": self._key(), "keywords": kw,
                              "city": city, "citylimit": "true",
                              "types": "060000|110000", "offset": 10, "page": 1,
                              "extensions": "all"},
                      timeout=15)
        data = r.json()
        if data.get("status") != "1":
            return []
        pois = data.get("pois") or []
        center = self._center(city)
        clng, clat = (float(x) for x in center.split(","))
        out = []
        for i, poi in enumerate(pois[:limit]):
            biz = poi.get("biz_ext") or {}
            status, status_text_i = self._open_status(biz)
            try:
                rating = float(biz.get("rating") or 0)
            except ValueError:
                rating = 0.0
            try:
                cost = int(float(biz.get("cost") or 0))
            except ValueError:
                cost = 0
            lnglat = (poi.get("location") or "").split(",")
            dist_m = 0
            if len(lnglat) == 2:
                try:
                    dist_m = self._haversine_m(clng, clat,
                                               float(lnglat[0]), float(lnglat[1]))
                except ValueError:
                    dist_m = 0
            out.append({
                "id": poi.get("id") or f"amaptext{i}",
                "name": poi.get("name", ""),
                "tags": [t.strip() for t in (poi.get("type") or "").split(";")[:3] if t.strip()],
                "distance_m": dist_m,
                "rating": rating,
                "avg_price": cost,
                "open_status": status,
                "open_status_text": status_text_i or status,
                "hours_text": (biz.get("opentime2") or biz.get("opentime")
                               or "数据源未提供"),
                "address": (poi.get("address") or "") + f"（{city}）",
                "phone": poi.get("tel") or "",
                "nav_url": (f"https://uri.amap.com/marker?position={lnglat[0]},{lnglat[1]}"
                            f"&name={poi.get('name', '')}") if len(lnglat) == 2 else "",
            })
        self.cache_put(cache_key, out, self.cfg.get("providers.places.cache_ttl_s", 600))
        return out[:limit]

    async def _tencent_pois(self, city: str, keywords: str,
                            limit: int = 10) -> list[dict]:
        """腾讯位置服务周边检索（个人 5000 次/天）。无评分/营业时间——字段如实置空。

        Key 未配置时返回空列表（优雅降级为仅高德）。
        """
        import os
        import httpx
        key = os.environ.get(
            self.cfg.get("providers.places.real.tencent_key_env",
                         "LIFE_AGENT_TENCENT_MAP_KEY"), "").strip()
        if not key:
            return []
        try:
            center = self._center(city)
            clng, clat = center.split(",")
            r = httpx.get("https://apis.map.qq.com/ws/place/v1/search",
                          params={"key": key,
                                  "boundary": f"nearby({clat},{clng},5000,1)",
                                  "keyword": keywords or "商场", "page_size": limit},
                          timeout=15)
            data = r.json()
            if data.get("status") != 0:
                return []
            out = []
            for i, p in enumerate((data.get("data") or [])[:limit]):
                loc = p.get("location") or {}
                clng_f, clat_f = float(clng), float(clat)
                try:
                    dist_m = self._haversine_m(clng_f, clat_f,
                                               float(loc.get("lng")), float(loc.get("lat")))
                except (TypeError, ValueError):
                    dist_m = 0
                out.append({
                    "id": f"tencent_{p.get('id', i)}",
                    "name": p.get("title", ""),
                    "tags": [t.strip() for t in (p.get("category") or "").split(":")[-1:] if t.strip()],
                    "distance_m": dist_m,
                    "rating": 0.0,               # 腾讯 WebService 不提供评分
                    "avg_price": 0,
                    "open_status": "unknown",
                    "open_status_text": "营业时间未知",
                    "hours_text": "数据源未提供",
                    "address": p.get("address") or "",
                    "phone": p.get("tel") or "",
                    "nav_url": (f"https://apis.map.qq.com/uri/v1/marker?marker"
                                f"=coord:{loc.get('lat')},{loc.get('lng')};title:{p.get('title', '')}"),
                    "source": "tencent",
                })
            return out
        except httpx.HTTPError:
            return []

    async def search_pois(self, city: str, types: str, keywords: str,
                          limit: int = 8) -> list[dict]:
        """通用 POI 检索（v3 + extensions=all，含评分/人均/营业时间深度数据）。

        types 为高德分类码（060100=购物/商场、110000=风景名胜等）。
        商场/景点工具走本方法；餐厅的 search_restaurants 保持独立实现防回归。
        """
        import httpx
        kw = keywords or ""
        cache_key = f"amap:pois:{city}:{types}:{kw}"
        cached = self.cache_get(cache_key)
        if cached is not None:
            return cached[:limit]

        r = httpx.get(f"{self._API}/place/around",
                      params={"key": self._key(),
                              "location": self._center(city),
                              "keywords": kw, "types": types,
                              "radius": 5000, "offset": 10, "page": 1,
                              "extensions": "all"},
                      timeout=15)
        data = r.json()
        if data.get("status") != "1":
            infocode = data.get("infocode", "")
            hint = ("（日配额用尽或 Key 无权限）" if infocode in ("10044", "10021") else "")
            raise ProviderError(f"高德 POI 检索失败：{data.get('info')}{hint}")
        pois = data.get("pois") or []

        status_text = {"open": "营业中", "closing_soon": "即将打烊",
                       "closed": "已打烊", "unknown": "营业时间未知"}
        center = self._center(city)
        clng, clat = (float(x) for x in center.split(","))
        out = []
        for i, poi in enumerate(pois[:limit]):
            biz = poi.get("biz_ext") or {}
            status, status_text_i = self._open_status(biz)
            try:
                rating = float(biz.get("rating") or 0)
            except ValueError:
                rating = 0.0
            try:
                cost = int(float(biz.get("cost") or 0))
            except ValueError:
                cost = 0
            lnglat = (poi.get("location") or "").split(",")
            dist_m = 0
            if len(lnglat) == 2:
                try:
                    dist_m = self._haversine_m(clng, clat,
                                               float(lnglat[0]), float(lnglat[1]))
                except ValueError:
                    dist_m = 0
            out.append({
                "id": poi.get("id") or f"amap{i}",
                "name": poi.get("name", ""),
                "tags": [t.strip() for t in (poi.get("type") or "").split(";")[:3] if t.strip()],
                "distance_m": dist_m,
                "rating": rating,
                "avg_price": cost,
                "open_status": status,
                "open_status_text": status_text_i or status_text.get(status, ""),
                "hours_text": (biz.get("opentime2") or biz.get("opentime")
                               or "数据源未提供"),
                "address": (poi.get("address") or "") + f"（{city}）",
                "phone": poi.get("tel") or "",
                "nav_url": (f"https://uri.amap.com/marker?position={lnglat[0]},{lnglat[1]}"
                            f"&name={poi.get('name', '')}") if len(lnglat) == 2 else "",
            })
        self.cache_put(cache_key, out, self.cfg.get("providers.places.cache_ttl_s", 600))
        return out[:limit]

    @staticmethod
    def _haversine_m(lng1: float, lat1: float, lng2: float, lat2: float) -> int:
        from math import radians, sin, cos, asin, sqrt
        lng1, lat1, lng2, lat2 = map(radians, (lng1, lat1, lng2, lat2))
        h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
        return int(2 * 6371000 * asin(sqrt(h)))

    def _map_rows(self, pois: list[dict], kw: str, city: str,
                  limit: int) -> list[dict]:
        status_text = {"open": "营业中", "closing_soon": "即将打烊",
                       "closed": "已打烊", "unknown": "营业时间未知"}
        out = []
        for i, poi in enumerate(pois[:limit]):
            name = poi.get("name", "")
            biz = poi.get("biz_ext") or {}
            status, status_text_i = self._open_status(biz)
            try:
                rating = float(biz.get("rating") or 0)
            except ValueError:
                rating = 0.0
            try:
                cost = int(float(biz.get("cost") or 0))
            except ValueError:
                cost = 0
            lnglat = (poi.get("location") or "").split(",")
            try:
                dist_m = int(float(poi.get("distance") or 0))
            except ValueError:
                dist_m = 0
            if not dist_m and len(lnglat) == 2 and ",".join(lnglat).replace(".", "").replace("-", "").isdigit():
                try:
                    clng, clat = map(float, self._center(city).split(","))
                    dist_m = self._haversine_m(clng, clat, float(lnglat[0]), float(lnglat[1]))
                except (ValueError, ProviderError):
                    dist_m = 0
            out.append({
                "id": poi.get("id") or f"amap{i}",
                "name": name,
                "cuisine": kw,
                "tags": [t.strip() for t in (poi.get("type") or "").split(";")[:2] if t.strip()],
                "distance_m": dist_m,
                "rating": rating,
                "rating_count": 0,          # 高德不提供评分数
                "avg_price": cost,
                "hours": [],
                "open_status": status,
                "open_status_text": status_text_i or status_text.get(status, ""),
                "hours_text": (biz.get("opentime2")
                               or biz.get("opentime") or "数据源未提供"),
                "delivery": False,          # 高德 POI 无外卖字段，前端按钮按 real 模式隐藏
                "takeaway": False,
                "address": (poi.get("address") or "") + f"（{city}）",
                "phone": poi.get("tel") or "",
                "nav_url": (f"https://uri.amap.com/marker?position={lnglat[0]},{lnglat[1]}"
                            f"&name={name}") if len(lnglat) == 2 else "",
            })
        out.sort(key=lambda x: x["distance_m"])
        return out
