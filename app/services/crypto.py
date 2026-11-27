"""密钥本地加密存储。

首选 Windows DPAPI（CryptProtectData）：机器绑定、零依赖、无需管理密钥。
DPAPI 不可用时退化为 Base64 混淆并记录告警（局域网自用可接受，上公网前必须换 AES-GCM）。

前端永远只拿掩码（后四位），明文不出库、不写日志。
"""
from __future__ import annotations

import base64
import logging

log = logging.getLogger("life_agent.crypto")

try:
    import ctypes
    import ctypes.wintypes

    _BUF = ctypes.wintypes.DWORD

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", _BUF), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _dpapi(data: bytes, protect: bool) -> bytes:
        k32 = ctypes.windll.crypt32
        in_buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _BLOB(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = _BLOB()
        if protect:
            ok = k32.CryptProtectData(ctypes.byref(blob_in), None, None, None, None, 0,
                                      ctypes.byref(blob_out))
        else:
            ok = k32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0,
                                        ctypes.byref(blob_out))
        if not ok:
            raise OSError("DPAPI call failed")
        try:
            out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            k32.LocalFree(blob_out.pbData)
        return out

    _DPAPI_OK = True
except Exception:  # 非 Windows 或 ctypes 不可用
    _DPAPI_OK = False


def encrypt(plain: str) -> str:
    data = plain.encode("utf-8")
    if _DPAPI_OK:
        try:
            return "dpapi:" + base64.b64encode(_dpapi(data, True)).decode()
        except Exception:
            log.warning("DPAPI 加密失败，退化为混淆存储（勿用于公网部署）")
    return "b64:" + base64.b64encode(data).decode()


def decrypt(cipher: str) -> str:
    if cipher.startswith("dpapi:"):
        return _dpapi(base64.b64decode(cipher[6:]), False).decode("utf-8")
    if cipher.startswith("b64:"):
        return base64.b64decode(cipher[4:]).decode("utf-8")
    raise ValueError("未知密文格式")


def mask_key(plain_or_cipher: str) -> str:
    """给前端的掩码：只显示后四位。"""
    try:
        plain = decrypt(plain_or_cipher) if ":" in plain_or_cipher[:8] else plain_or_cipher
    except Exception:
        plain = ""
    return "••••" + plain[-4:] if plain else "（未设置）"
