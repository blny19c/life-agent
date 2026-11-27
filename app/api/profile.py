"""个人档案：读 / 写 / 清空 / 导出。"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import Response
from pydantic import BaseModel

from ..config import get_config
from ..services import profile_service
from ..services.profile_service import save_profile

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("")
def get_profile():
    return profile_service.get_profile(get_config().user_id)


@router.get("/fields")
def get_fields():
    """字段定义（前端表单由它驱动，字段增删不用改前端代码）。"""
    return profile_service.FIELDS


class ProfileIn(BaseModel):
    structured: dict | None = None
    free_text: str | None = None


@router.put("")
def save_profile(body: ProfileIn):
    data = profile_service.save_profile(body.structured, body.free_text,
                                        get_config().user_id)
    return data


@router.get("/export")
def export_profile():
    content = profile_service.export_profile(get_config().user_id)
    return Response(content=content, media_type="application/json",
                    headers={"Content-Disposition":
                             'attachment; filename="life_agent_profile.json"'})


@router.delete("")
def clear_profile():
    profile_service.clear_profile(get_config().user_id)
    return {"ok": True}


# ------------------------------------------------------- 位置定位（0.10.0）

class LocationIn(BaseModel):
    lat: float | None = None
    lng: float | None = None


def _amap_key() -> str:
    """从 places provider 取高德 Key（避免在 API 层重复读 .env）。"""
    from ..core.providers.registry import get_provider
    places = get_provider("places")
    if not hasattr(places, "_key"):
        raise ProviderNotConfigured("需要真实数据源（高德 Key）")
    return places._key()


def _apply_location(user_id: str, city: str, district: str,
                    location_text: str, coords: str | None = None) -> dict:
    """把定位结果写入该用户的档案（city 是多用户城市链路的生效键）。

    coords: "lng,lat" 精确坐标——周边检索/出行距离以它为圆心（0.10.1）。
    """
    cur = profile_service.get_profile(user_id)
    structured = dict(cur.get("structured") or {})
    structured["city"] = city
    structured["location_text"] = location_text
    if district:
        structured["location_district"] = district
    else:
        structured.pop("location_district", None)
    if coords:
        structured["location_coords"] = coords
    profile_service.save_profile(structured, cur.get("free_text"), user_id)
    return {"city": city, "district": district, "location_text": location_text}


@router.post("/location")
async def locate_by_coords(body: LocationIn):
    """浏览器精确定位：前端拿到经纬度后调这里 → 高德逆地理编码 → 存档案。"""
    import httpx
    from fastapi import HTTPException
    from ..core.providers.base import ProviderNotConfigured
    cfg = get_config()
    user_id = cfg.user_id
    try:
        key = _amap_key()
    except ProviderNotConfigured as e:
        raise HTTPException(400, str(e))
    try:
        r = httpx.get("https://restapi.amap.com/v3/geocode/regeo",
                      params={"key": key,
                              "location": f"{body.lng:.6f},{body.lat:.6f}",
                              "extensions": "base"},
                      timeout=10)
        d = r.json().get("regeocode") or {}
        comp = d.get("addressComponent") or {}
        city = comp.get("city") or comp.get("province") or ""
        if isinstance(city, list):   # 直辖市 city 为空数组
            city = comp.get("province") or ""
        district = comp.get("district") or ""
        if isinstance(district, list):
            district = ""
        if not city:
            raise HTTPException(400, "定位成功但未能识别城市，请手动填写所在城市")
        text = f"{comp.get('province') or ''}{city}{district}".replace("省", "省 ")
        result = _apply_location(user_id, city.strip(), district.strip(),
                             d.get("formatted_address") or text.strip(),
                             coords=f"{body.lng:.6f},{body.lat:.6f}")
        return {"ok": True, **result}
    except httpx.HTTPError:
        raise HTTPException(502, "定位服务暂时不可用，请稍后再试")


@router.post("/ip-locate")
def locate_by_ip(request: "Request"):
    """兜底定位：按请求来源 IP 判断城市（市级精度，部分网络无数据）。"""
    import httpx
    from fastapi import HTTPException, Request
    from ..core.providers.base import ProviderNotConfigured
    cfg = get_config()
    user_id = cfg.user_id
    try:
        key = _amap_key()
    except ProviderNotConfigured as e:
        raise HTTPException(400, str(e))
    ip = request.client.host if request.client else ""
    if not ip or ip.startswith(("127.", "10.", "192.168.", "172.")):
        raise HTTPException(400, "无法从内网地址判断位置，请手动填写城市")
    r = httpx.get("https://restapi.amap.com/v3/ip",
                  params={"key": key, "ip": ip}, timeout=10)
    d = r.json()
    city = (d.get("city") or "").strip()
    if isinstance(city, list):
        city = ""
    if not city:
        raise HTTPException(400, "暂时无法通过 IP 判断城市，请手动填写所在城市")
    province = (d.get("province") or "").strip()
    adcode = (d.get("adcode") or "").strip()
    result = _apply_location(user_id, city, "", f"{province}{city}")
    return {"ok": True, **result, "adcode": adcode}
