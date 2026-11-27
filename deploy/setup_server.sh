#!/usr/bin/env bash
# Life Agent 服务器一键初始化（Ubuntu 22.04，root 或 sudo 执行）
set -e
APP=/opt/life-agent

echo "=== 1. 系统依赖 ==="
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip curl > /dev/null

echo "=== 2. Python 虚拟环境 ==="
cd $APP
python3 -m venv venv
./venv/bin/pip install --upgrade pip -q
./venv/bin/pip install -r requirements.txt -q
./venv/bin/pip install "uvicorn[standard]" -q

echo "=== 3. 数据目录 ==="
mkdir -p $APP/data/backups

echo "=== 4. systemd 服务 ==="
cp deploy/life-agent.service /etc/systemd/system/life-agent.service
systemctl daemon-reload
systemctl enable life-agent
systemctl restart life-agent

echo "=== 5. Caddy（自动 HTTPS）==="
if ! command -v caddy &> /dev/null; then
  apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https curl > /dev/null
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg 2>/dev/null
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-stable.list > /dev/null
  apt-get update -qq
  apt-get install -y -qq caddy > /dev/null
fi
# Caddyfile 先不启用（等域名解析+备案通过后再 reload），避免启动报证书错误
cp deploy/Caddyfile /etc/caddy/Caddyfile.deployment 2>/dev/null || true

echo "=== 6. 验证 ==="
sleep 2
systemctl is-active life-agent && echo "服务已启动"
curl -s -o /dev/null -w "本机 8000 探活: HTTP %{http_code}\n" http://127.0.0.1:8000/api/health

echo ""
echo "初始化完成。下一步："
echo "  1) cp deploy/env.production.example .env && nano .env  （确认 multi_user）"
echo "  2) 浏览器 http://106.55.129.155 注册账号"
echo "  3) 备案通过 + DNS 解析后，再启用域名（见 README 步骤 6）"
