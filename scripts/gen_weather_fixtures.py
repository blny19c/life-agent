"""生成 fixtures/weather_*.json 四套 mock 天气场景。

用法: python scripts/gen_weather_fixtures.py
输出: fixtures/weather_autumn.json 等 4 个文件（数据确定性生成，可重复运行）
"""
import json
import math
import random
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"

SCENARIOS = {
    "autumn": {
        "base_temp": 14.0, "amplitude": 4.0, "condition": "多云",
        "humidity": 62, "precip_base": 15, "wind_kph": 12, "wind_dir": "东北",
        "uv": 3, "aqi": 58, "aqi_level": "良", "seed": 42,
        "daily_3d": [
            {"date_offset": 1, "high": 18, "low": 10, "condition": "小雨转阴", "precip": 70},
            {"date_offset": 2, "high": 17, "low": 9, "condition": "阴", "precip": 30},
        ],
        "alerts": [],
    },
    "summer": {
        "base_temp": 31.0, "amplitude": 4.5, "condition": "晴",
        "humidity": 55, "precip_base": 5, "wind_kph": 8, "wind_dir": "南",
        "uv": 9, "aqi": 72, "aqi_level": "良", "seed": 7,
        "daily_3d": [
            {"date_offset": 1, "high": 36, "low": 27, "condition": "晴", "precip": 10},
            {"date_offset": 2, "high": 35, "low": 26, "condition": "多云", "precip": 20},
        ],
        "alerts": [{"kind": "heat", "text": "午后最高气温可达 36℃，注意防暑补水"}],
    },
    "winter": {
        "base_temp": 2.0, "amplitude": 3.0, "condition": "晴",
        "humidity": 38, "precip_base": 5, "wind_kph": 22, "wind_dir": "西北",
        "uv": 2, "aqi": 95, "aqi_level": "良", "seed": 11,
        "daily_3d": [
            {"date_offset": 1, "high": 6, "low": -1, "condition": "晴", "precip": 5},
            {"date_offset": 2, "high": 4, "low": -3, "condition": "多云", "precip": 15},
        ],
        "alerts": [{"kind": "cold", "text": "风寒效应明显，体感温度低于气温 3–4℃"}],
    },
    "rain": {
        "base_temp": 16.0, "amplitude": 2.5, "condition": "小雨",
        "humidity": 88, "precip_base": 80, "wind_kph": 18, "wind_dir": "北",
        "uv": 1, "aqi": 35, "aqi_level": "优", "seed": 23,
        "rain_stops_hour": 18,
        "daily_3d": [
            {"date_offset": 1, "high": 19, "low": 14, "condition": "阴", "precip": 30},
            {"date_offset": 2, "high": 21, "low": 15, "condition": "多云", "precip": 10},
        ],
        "alerts": [{"kind": "rain", "text": "14:00–18:00 小雨渐止，傍晚后转阴"}],
    },
}


def _feels_like(temp: float, humidity: int, wind_kph: float) -> float:
    """简化体感：高温高湿加成、低温风寒削弱（教学用近似，非标准公式）。"""
    if temp >= 28:
        return round(temp + (humidity - 50) / 25.0, 1)
    return round(temp - wind_kph / 12.0, 1)


def gen_scenario(name: str, cfg: dict, city: str = "杭州市") -> dict:
    rng = random.Random(cfg["seed"])
    hourly = []
    for h in range(24):
        # 温度日变化：最低 5 点、最高 14 点
        temp = cfg["base_temp"] + cfg["amplitude"] * math.sin((h - 5) / 24 * 2 * math.pi) \
               + rng.uniform(-0.6, 0.6)
        temp = round(temp, 1)
        precip = cfg["precip_base"]
        cond = cfg["condition"]
        if "rain_stops_hour" in cfg:  # rain 场景：18 点后雨停
            if h >= cfg["rain_stops_hour"]:
                precip = rng.randint(10, 25)
                cond = "阴"
        if cfg["precip_base"] < 20 and 14 <= h <= 16:  # 夏季午后偶发对流
            precip = max(precip, rng.choice([5, 10, 15]))
        hourly.append({
            "hour": f"{h:02d}:00",
            "temp_c": temp,
            "feels_like_c": _feels_like(temp, cfg["humidity"], cfg["wind_kph"]),
            "condition": cond,
            "precip_prob_pct": precip,
        })
    cur = hourly[9]  # 以上午 9 点为"当前"快照
    daily = [{
        "date_offset": 0, "high_c": round(max(x["temp_c"] for x in hourly)),
        "low_c": round(min(x["temp_c"] for x in hourly)),
        "condition": cfg["condition"], "precip_prob_pct": cfg["precip_base"],
    }] + [{
        "date_offset": d["date_offset"], "high_c": d["high"], "low_c": d["low"],
        "condition": d["condition"], "precip_prob_pct": d["precip"],
    } for d in cfg["daily_3d"]]
    return {
        "scenario": name,
        "city": city,
        "note": "mock 数据，由 scripts/gen_weather_fixtures.py 生成",
        "current": {
            "temp_c": cur["temp_c"], "feels_like_c": cur["feels_like_c"],
            "condition": cfg["condition"], "humidity_pct": cfg["humidity"],
            "precip_prob_pct": cur["precip_prob_pct"],
            "wind_dir": cfg["wind_dir"], "wind_kph": cfg["wind_kph"],
            "uv_index": cfg["uv"], "aqi": cfg["aqi"], "aqi_level": cfg["aqi_level"],
        },
        "hourly": hourly,
        "daily_3d": daily,
        "alerts": cfg["alerts"],
    }


if __name__ == "__main__":
    FIXTURES.mkdir(exist_ok=True)
    for name, cfg in SCENARIOS.items():
        path = FIXTURES / f"weather_{name}.json"
        path.write_text(
            json.dumps(gen_scenario(name, cfg), ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"written {path}")
