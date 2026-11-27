"""天气 Provider 接口与实现。

归一化输出结构（与 fixtures/weather_*.json 同构）：
{city, current{...}, hourly[24], daily_3d[3], alerts[]}
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime

from ..base import BaseProvider, ProviderError, ProviderNotConfigured

SCOPES = ("today", "hourly", "3day")


class WeatherProviderBase(BaseProvider):
    vendor = "abstract"

    async def get_weather(self, city: str, scope: str = "today") -> dict:
        """scope: today(概要+3日) / hourly(逐小时) / 3day(三日预报)。"""
        raise NotImplementedError

    # mock/real 共用：按 scope 裁剪
    @staticmethod
    def _clip(data: dict, scope: str) -> dict:
        out = dict(data)
        if scope == "hourly":
            out.pop("daily_3d", None)
        elif scope == "3day":
            out.pop("hourly", None)
        return out

    @staticmethod
    def _validate_scope(scope: str) -> str:
        if scope not in SCOPES:
            raise ProviderError(f"不支持的查询范围：{scope}")
        return scope


class MockWeatherProvider(WeatherProviderBase):
    """mock 实现：读 fixtures/weather_{scenario}.json，按小时缓存。"""

    vendor = "mock"

    async def get_weather(self, city: str, scope: str = "today") -> dict:
        self._validate_scope(scope)
        scenario = self.cfg.get("providers.weather.scenario", "autumn")
        ttl = int(self.cfg.get("providers.weather.cache_ttl_s", 3600))
        key = f"weather:{city}:{scope}:{scenario}"
        cached = self.cache_get(key)
        if cached is not None:
            return cached
        data = self.load_fixture(self.cfg, f"weather_{scenario}.json")
        # mock 数据只有一个城市；用户切换城市时仅替换城市名（数据结构不变）
        data = dict(data)
        data["city"] = city
        result = self._clip(data, scope)
        self.cache_put(key, result, ttl)
        return result


class RealWeatherProvider(WeatherProviderBase):
    """和风天气实现（免费订阅 1000 次/天）。

    配置：providers.weather.real.vendor = "qweather"
          providers.weather.real.api_key_env = "LIFE_AGENT_QWEATHER_KEY"
    注册：https://dev.qweather.com → 控制台创建 Key（免费订阅）
          ⚠ 需单独开通 GeoAPI（城市搜索），否则查城市 ID 会 404。
    免费订阅含：实时天气 / 3 天预报 / 基础空气质量 / 天气预警 / GeoAPI。
    映射说明：和风免费版无逐小时与降水概率字段——hourly 返回空列表，
    降水概率按降水量(mm)分档估算并在 payload.precip_source 中标注。
    """

    vendor = "qweather"
    _API = "https://devapi.qweather.com/v7"
    _GEO = "https://geoapi.qweather.com/v2"

    def _hosts(self) -> tuple[str, str]:
        """返回 (API, GEO) 基础地址。和风 2026 新版给每个用户分配专属 API Host，
        配置了 LIFE_AGENT_QWEATHER_API_HOST 时全部请求走该 Host：
        https://<host>/v7/... 与 https://<host>/geo/v2/...。"""
        import os
        host = os.environ.get("LIFE_AGENT_QWEATHER_API_HOST", "").strip()
        # 防御粘贴错误：剥离中文括号注释与一切非 ASCII 字符（Host 只可能是 ASCII 域名）
        host = host.split("（")[0].split("(")[0].strip()
        host = "".join(ch for ch in host if ord(ch) < 128)
        if not host:
            return self._API, self._GEO
        base = f"https://{host.strip().rstrip('/')}"
        return f"{base}/v7", f"{base}/geo/v2"

    def _key(self) -> str:
        import os
        env_name = self.cfg.get("providers.weather.real.api_key_env",
                                "LIFE_AGENT_QWEATHER_KEY")
        key = os.environ.get(env_name, "").strip()
        if not key:
            raise ProviderNotConfigured(
                f"和风天气 Key 未配置：请在 .env 里设置 {env_name}=<你的Key> "
                "（dev.qweather.com 控制台创建，需开通 GeoAPI）。")
        return key

    def _city_info(self, city: str) -> dict:
        """GeoAPI 城市查询 → {"id": LocationID, "lat": str, "lon": str}，缓存 7 天。"""
        import httpx
        key = self._key()
        cache_key = f"qweather:cityinfo:{city}"
        cached = self.cache_get(cache_key)
        if cached:
            return cached
        api, geo = self._hosts()
        r = httpx.get(f"{geo}/city/lookup",
                      params={"location": city, "key": key}, timeout=15)
        data = r.json()
        if data.get("code") != "200" or not data.get("location"):
            raise ProviderError(f"和风 GeoAPI 查不到城市「{city}」（code={data.get('code')}），"
                                "请确认控制台已开通 GeoAPI 服务。")
        loc = data["location"][0]
        info = {"id": loc["id"], "lat": loc["lat"], "lon": loc["lon"]}
        self.cache_put(cache_key, info, 7 * 24 * 3600)
        return info

    def _get(self, path: str, city_id: str) -> dict:
        import httpx
        api, _geo = self._hosts()
        r = httpx.get(f"{api}/{path}",
                      params={"location": city_id, "key": self._key()}, timeout=15)
        data = r.json()
        if data.get("code") != "200":
            raise ProviderError(f"和风 {path} 返回 code={data.get('code')}")
        return data

    @staticmethod
    def _precip_prob(mm: str | float | None) -> int:
        """和风免费版无降水概率，按降水量(mm)分档估算。"""
        try:
            v = float(mm or 0)
        except (TypeError, ValueError):
            v = 0.0
        if v <= 0:
            return 0
        if v < 1:
            return 30
        if v < 5:
            return 60
        return 90

    def _life_indices(self, city_id: str) -> dict[int, dict]:
        """和风生活指数（免费订阅包含）：运动/洗车/穿衣/钓鱼/紫外线/旅游。
        返回 {type: {name, level, category, text}}；失败返回 {}。"""
        import httpx
        try:
            api, _geo = self._hosts()
            r = httpx.get(f"{api}/indices/1d",
                          params={"key": self._key(), "location": city_id,
                                  "type": "1,2,3,4,5,6"},
                          timeout=15)
            data = r.json()
            if data.get("code") == "200":
                out = {}
                for it in (data.get("daily") or []):
                    try:
                        tp = int(it.get("type") or 0)
                    except (TypeError, ValueError):
                        continue
                    out[tp] = {"name": it.get("name") or "", "level": it.get("level") or "",
                               "category": it.get("category") or "", "text": it.get("text") or ""}
                return out
        except (httpx.HTTPError, KeyError, ValueError):
            pass
        return {}

    def _uv_from_indices(self, city_id: str) -> tuple[float, str, str] | None:
        """和风生活指数（type=5 紫外线），免费订阅包含。
        返回 (等级数字, 等级文案, 建议文案)；失败 None。"""
        import httpx
        try:
            api, _geo = self._hosts()
            r = httpx.get(f"{api}/indices/1d",
                          params={"key": self._key(), "location": city_id, "type": "5"},
                          timeout=15)
            data = r.json()
            if data.get("code") == "200":
                d0 = (data.get("daily") or [None])[0]
                if d0:
                    try:
                        lvl = float(d0.get("level") or 0)
                    except (TypeError, ValueError):
                        lvl = 0.0
                    return lvl, d0.get("category") or "", d0.get("text") or ""
        except (httpx.HTTPError, KeyError, ValueError):
            pass
        return None

    def _uv_index(self, lat: str, lon: str) -> tuple[float, str]:
        """UV 指数来自 Open-Meteo（免费无 Key）。和风免费版不含 UV。

        坐标为 GCJ-02（和风），Open-Meteo 用 WGS-84——偏差数百米，对城市级 UV 无影响。
        双通道容错：先按系统代理请求，失败换直连；仍失败降级 (0, unavailable)。
        当日缓存 6 小时。
        """
        cache_key = f"openmeteo:uv:{lat}:{lon}:{date.today().isoformat()}"
        cached = self.cache_get(cache_key)
        if cached is not None:
            return cached
        import httpx
        params = {"latitude": lat, "longitude": lon, "daily": "uv_index_max",
                  "timezone": "auto", "forecast_days": 1}
        uv, source = 0.0, "unavailable"
        for client_kwargs in ({}, {"trust_env": False}):
            try:
                r = httpx.get("https://api.open-meteo.com/v1/forecast",
                              params=params, timeout=12, **client_kwargs)
                vals = ((r.json().get("daily") or {}).get("uv_index_max") or [])
                if vals and vals[0] is not None:
                    uv = round(float(vals[0]), 1)
                    source = "openmeteo"
                    break
            except (httpx.HTTPError, KeyError, ValueError):
                continue
        result = (uv, source)
        self.cache_put(cache_key, result, 6 * 3600)
        return result

    async def get_weather(self, city: str, scope: str = "today") -> dict:
        self._validate_scope(scope)
        ttl = int(self.cfg.get("providers.weather.cache_ttl_s", 600))
        cache_key = f"qweather:{city}:{scope}"
        cached = self.cache_get(cache_key)
        if cached is not None:
            return cached

        city_info = self._city_info(city)
        city_id = city_info["id"]
        now = self._get("weather/now", city_id)["now"]
        daily = self._get("weather/3d", city_id)["daily"]

        # 空气质量与预警已迁移到新版接口（坐标定位）。注意：这两个接口不在
        # /v7 命名空间下，正确路径是 https://<host>/airquality/v1/...（不带 /v7），
        # 拼错会 404。失败不致命（记日志降级为空），但不把空数据的问题藏起来。
        import httpx
        import logging
        air, warnings = {}, []
        api, _geo = self._hosts()
        root = api.rsplit("/v7", 1)[0]          # https://<专属host>
        key = self._key()
        try:
            r = httpx.get(f"{root}/airquality/v1/current/{city_info['lat']}/{city_info['lon']}",
                          params={"key": key}, timeout=15)
            data = r.json()
            if r.status_code != 200:
                raise ProviderError(f"airquality {r.status_code}: {r.text[:120]}")
            # 新版结构：indexes 数组，取中国标准 AQI（cn-mee）条目
            idx_list = data.get("indexes") or []
            air = next((ix for ix in idx_list if ix.get("code") == "cn-mee"),
                       idx_list[0] if idx_list else {})
        except (ProviderError, httpx.HTTPError, KeyError, ValueError) as e:
            logging.getLogger("life_agent.providers.weather").warning(
                "空气质量获取失败（降级为空）：%s", e)
        try:
            r = httpx.get(f"{root}/weatheralert/v1/current/{city_info['lat']}/{city_info['lon']}",
                          params={"key": key}, timeout=15)
            data = r.json()
            if r.status_code != 200:
                raise ProviderError(f"weatheralert {r.status_code}: {r.text[:120]}")
            warnings = data.get("warning") or []
        except (ProviderError, httpx.HTTPError, KeyError, ValueError) as e:
            logging.getLogger("life_agent.providers.weather").warning(
                "天气预警获取失败（降级为空）：%s", e)

        weekdays = "一二三四五六日"
        # 生活指数（运动/洗车/穿衣/钓鱼/紫外线/旅游，免费订阅包含）；UV 从中取 type=5
        indices = self._life_indices(city_id)
        uv5 = indices.get(5)
        if uv5:
            uv = float(uv5.get("level") or 0)
            uv_category, uv_text = uv5.get("category"), uv5.get("text")
            uv_source = "qweather_indices"
        else:
            # 备用：Open-Meteo（免费无 Key），仍失败则 0
            uv, uv_source = self._uv_index(city_info["lat"], city_info["lon"])
            uv_category, uv_text = "", ""
        today = date.today()
        today = date.today()
        daily_3d = []
        for i, d in enumerate(daily[:3]):
            fx = datetime.strptime(d["fxDate"], "%Y-%m-%d").date()
            offset = (fx - today).days
            daily_3d.append({
                "date_offset": offset,
                "high_c": float(d["tempMax"]),
                "low_c": float(d["tempMin"]),
                "condition": d["textDay"],
                "precip_prob_pct": self._precip_prob(d.get("precip")),
                "date_label": f"{fx.month}月{fx.day}日（周{weekdays[fx.weekday()]}）",
            })

        try:
            aqi = int(float(air.get("aqi") or air.get("aqiDisplay") or 0))
        except (TypeError, ValueError):
            aqi = 0

        wind_scale = float(now.get("windScale") or 0)
        payload = {
            "city": city,
            "date": today.isoformat(),
            "current": {
                "temp_c": float(now.get("temp") or 0),
                "feels_like_c": float(now.get("feelsLike") or 0),
                "condition": now.get("text") or "",
                "humidity_pct": int(float(now.get("humidity") or 0)),
                "precip_prob_pct": self._precip_prob(now.get("precip")),
                "wind_dir": now.get("windDir") or "",
                "wind_kph": round(wind_scale * 7.5, 1),   # 风级近似换算 km/h
                "uv_index": uv,                           # 和风生活指数；失败经 Open-Meteo 或 0
                "aqi": aqi,
                "aqi_level": air.get("category") or "",
            },
            "hourly": [],                                 # 免费订阅无逐小时
            "daily_3d": daily_3d,
            "alerts": [{"kind": w.get("type") or w.get("alertType") or "预警",
                        "text": w.get("title") or w.get("txt") or
                                w.get("headline") or "气象预警"}
                       for w in warnings],
            "precip_source": "estimated_mm",              # 降水概率为估算
            "uv_source": uv_source,                       # uv_index 数据来源
            "uv_level": uv_category,                      # 紫外线等级文案（弱/中等/强）
            "uv_text": uv_text,                           # 防晒建议
            "indices": [{"type": tp, **v} for tp, v in indices.items()],  # 生活指数全家桶
        }
        result = self._clip(payload, scope)
        self.cache_put(cache_key, result, ttl)
        return result
