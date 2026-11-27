"""生成 N 个一次性邀请码并写入 config/default.yaml（公网多用户模式用）。

用法：python scripts/gen_invite_codes.py 10
"""
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import yaml  # noqa: E402

n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
p = Path(__file__).resolve().parents[1] / "config" / "default.yaml"
data = yaml.safe_load(p.read_text(encoding="utf-8"))
codes = [f"LA-{secrets.token_hex(4).upper()}" for _ in range(n)]
data.setdefault("auth", {})["invite_codes"] = (data.get("auth", {}).get("invite_codes") or []) + codes
p.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
print("已生成邀请码（用后即失效）：")
for c in codes:
    print(" ", c)
