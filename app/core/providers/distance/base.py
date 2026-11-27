"""路径/距离 Provider：出行方式耗时与成本估算。

接口：estimate(origin, dest, modes=None) →
[{mode, distance_km, minutes, cost_yuan, note}]

mock 实现：从地点字符串哈希出确定性距离（同一对地点结果稳定，可测试），
真实实现留空壳（第 6 批接高德/百度路径规划 API）。
"""
from __future__ import annotations

from ..base import BaseProvider, ProviderError, ProviderNotConfigured

# 出行方式：速度 km/h、起步成本、每公里成本、备注
MODE_TABLE = {
    "步行": {"speed_kmh": 4.5, "base_cost": 0.0, "per_km": 0.0, "max_km": 3.0},
    "骑行": {"speed_kmh": 12.0, "base_cost": 1.5, "per_km": 0.0, "max_km": 8.0},
    "公交": {"speed_kmh": 14.0, "base_cost": 2.0, "per_km": 0.0, "max_km": 25.0},
    "地铁": {"speed_kmh": 32.0, "base_cost": 3.0, "per_km": 0.3, "max_km": 40.0},
    "打车": {"speed_kmh": 28.0, "base_cost": 11.0, "per_km": 2.5, "max_km": None},
    "自驾": {"speed_kmh": 35.0, "base_cost": 0.0, "per_km": 0.9, "max_km": None},
}


def mock_distance_km(origin: str, dest: str) -> float:
    """确定性伪距离：同一对地点永远同值。0.5–14 km。"""
    import hashlib
    key = "→".join(sorted([origin, dest]))
    digest = hashlib.md5(key.encode("utf-8")).digest()
    return round(0.5 + (digest[0] * 256 + digest[1]) / 65535 * 13.5, 1)


class DistanceProviderBase(BaseProvider):
    vendor = "abstract"

    async def estimate(self, origin: str, dest: str,
                       modes: list[str] | None = None) -> list[dict]:
        raise NotImplementedError


class MockDistanceProvider(DistanceProviderBase):
    vendor = "mock"

    async def estimate(self, origin: str, dest: str,
                       modes: list[str] | None = None) -> list[dict]:
        km = mock_distance_km(origin, dest)
        out = []
        for mode, spec in MODE_TABLE.items():
            if modes and mode not in modes:
                continue
            if spec["max_km"] is not None and km > spec["max_km"]:
                continue  # 距离超出该方式合理范围
            minutes = max(2, int(km / spec["speed_kmh"] * 60) + 4)  # +4 分钟启停/等车
            cost = round(spec["base_cost"] + spec["per_km"] * km, 1)
            near_limit = spec["max_km"] is not None and km > spec["max_km"] * 0.8
            out.append({"mode": mode, "distance_km": km,
                        "minutes": minutes, "cost_yuan": cost,
                        "note": "距离接近该方式合理上限" if near_limit else ""})
        out.sort(key=lambda x: x["minutes"])
        return out


class RealDistanceProvider(DistanceProviderBase):
    """高德路径规划实现（个人认证：各模式 5000 次/天，按 (起,终) 缓存 1 小时）。

    配置：providers.distance.real.vendor = "amap"
          providers.distance.real.api_key_env = "LIFE_AGENT_AMAP_KEY"
          user.home_location = "lng,lat"（可选，起点；留空用城市中心）
    接口：步行 v3/direction/walking、骑行 v4/direction/bicycling、
          驾车 v3/direction/driving、公交 v3/direction/transit/integrated。
    费用：公交用返回的 cost；打车按驾车距离 × 常见费率估算并标注"估算"。
    目的地无法解析（如"会议室A"这类非真实地址）时抛 ProviderError，
    由上层降级为"距离数据不可用"。
    """

    vendor = "amap"
    _API = "https://restapi.amap.com/v3"
    _API_V4 = "https://restapi.amap.com/v4"

    def _key(self) -> str:
        import os
        env_name = self.cfg.get("providers.distance.real.api_key_env",
                                "LIFE_AGENT_AMAP_KEY")
        key = os.environ.get(env_name, "").strip()
        if not key:
            raise ProviderNotConfigured(
                f"高德 Key 未配置：请在 .env 里设置 {env_name}=<你的Key> "
                "（lbs.amap.com 创建 Web 服务 Key，完成个人认证）。")
        return key

    def _geocode(self, address: str, city: str) -> str:
        cache_key = f"amap:geo:{city}:{address}"
        cached = self.cache_get(cache_key)
        if cached:
            return cached
        import httpx
        r = httpx.get(f"{self._API}/geocode/geo",
                      params={"key": self._key(), "address": address, "city": city},
                      timeout=15)
        data = r.json()
        geos = data.get("geocodes") or []
        if data.get("status") != "1" or not geos:
            # 二次尝试：泛地名（如"西湖"）拼接城市前缀再查
            r = httpx.get(f"{self._API}/geocode/geo",
                          params={"key": self._key(), "address": f"{city}{address}",
                                  "city": city}, timeout=15)
            data = r.json()
            geos = data.get("geocodes") or []
        if data.get("status") != "1" or not geos:
            raise ProviderError(f"无法解析目的地「{address}」的坐标（高德地理编码无结果）")
        location = geos[0]["location"]
        self.cache_put(cache_key, location, 7 * 24 * 3600)
        return location

    def _center(self, city: str) -> str:
        home = (self.cfg.get("user.home_location") or "").strip()
        if home:
            return home
        return self._geocode(city, city)

    @staticmethod
    def _norm_duration(v) -> float:
        """v4 骑行返回毫秒、v3 返回秒——按量级归一化为秒。"""
        try:
            d = float(v)
        except (TypeError, ValueError):
            return 0.0
        return d / 1000 if d > 100000 else d

    async def estimate(self, origin: str, dest: str,
                       modes: list[str] | None = None) -> list[dict]:
        import httpx
        key = self._key()
        from ....services import profile_service as _ps
        city = _ps.get_user_city(self.cfg.user_id)
        o = self._center(city)
        d = self._geocode(dest, city)
        cache_key = f"amap:route:{o}:{d}"
        cached = self.cache_get(cache_key)
        if cached is None:
            cached = {}
            httpx_opts = {"timeout": 15, "params": {"key": key}}
            async with httpx.AsyncClient(**httpx_opts) as client:
                async def get(url, extra):
                    r = await client.get(url, params=extra)
                    return r.json()

                walk = await get(f"{self._API}/direction/walking",
                                 {"origin": o, "destination": d})
                paths = ((walk.get("route") or {}).get("paths") or [])
                cached["walk"] = (float(paths[0]["duration"]),
                                  float(paths[0]["distance"])) if paths else None

                bike = await get(f"{self._API_V4}/direction/bicycling",
                                 {"origin": o, "destination": d})
                bpaths = ((bike.get("data") or {}).get("paths") or [])
                cached["bike"] = (self._norm_duration(bpaths[0]["duration"]),
                                  float(bpaths[0]["distance"])) if bpaths else None

                drive = await get(f"{self._API}/direction/driving",
                                  {"origin": o, "destination": d})
                dpaths = ((drive.get("route") or {}).get("paths") or [])
                cached["drive"] = (float(dpaths[0]["duration"]),
                                   float(dpaths[0]["distance"])) if dpaths else None

                transit = await get(f"{self._API}/direction/transit/integrated",
                                    {"origin": o, "destination": d,
                                     "city": city, "cityd": city})
                transits = ((transit.get("route") or {}).get("transits") or [])
                if transits:
                    cached["transit"] = (
                        self._norm_duration(transits[0].get("duration")),
                        float(transits[0].get("walking_distance") or 0),
                        transits[0].get("cost"))
                else:
                    cached["transit"] = None
            self.cache_put(cache_key, cached, 3600)

        km = cached.get("drive") and cached["drive"][1] / 1000 or \
            cached.get("bike") and cached["bike"][1] / 1000 or 0.0
        out = []
        if cached.get("walk"):
            dur, dist = cached["walk"]
            out.append({"mode": "步行", "distance_km": round(dist / 1000, 1),
                        "minutes": int(dur / 60), "cost_yuan": 0.0,
                        "note": "按高德步行路径实测"})
        if cached.get("bike"):
            dur, dist = cached["bike"]
            out.append({"mode": "骑行", "distance_km": round(dist / 1000, 1),
                        "minutes": int(dur / 60), "cost_yuan": 1.5,
                        "note": "按高德骑行路径实测，含共享单车起步费"})
        if cached.get("transit"):
            dur, _walk, cost = cached["transit"]
            try:
                fare = float(cost) if cost not in (None, "", "0") else 3.0
            except (TypeError, ValueError):
                fare = 3.0
            out.append({"mode": "公交", "distance_km": round(km, 1),
                        "minutes": int(dur / 60), "cost_yuan": fare,
                        "note": "按高德公交路径实测（含地铁换乘）"})
        if cached.get("drive"):
            dur, dist = cached["drive"]
            fare = round(11 + 2.5 * dist / 1000, 1)
            out.append({"mode": "打车", "distance_km": round(dist / 1000, 1),
                        "minutes": int(dur / 60) + 4, "cost_yuan": fare,
                        "note": "时长按驾车路径实测，费用按常见网约车费率估算"})
        if cached.get("drive"):
            dur, dist = cached["drive"]
            out.append({"mode": "自驾", "distance_km": round(dist / 1000, 1),
                        "minutes": int(dur / 60), "cost_yuan": round(0.9 * dist / 1000, 1),
                        "note": "按驾车路径实测，费用为油费+停车估算"})

        keep = set(modes) if modes else None
        result = []
        for r in out:
            spec = MODE_TABLE[r["mode"]]
            if keep and r["mode"] not in keep:
                continue
            if spec["max_km"] is not None and km > spec["max_km"]:
                continue
            result.append(r)
        result.sort(key=lambda x: x["minutes"])
        return result
