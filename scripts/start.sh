#!/usr/bin/env bash
# Life Agent 一键启动（Linux/macOS/WSL/git-bash）
set -e
cd "$(dirname "$0")/.."
PY="${LIFE_AGENT_PYTHON:-python3}"

if [ ! -f web/dist/index.html ]; then
  echo "[Life Agent] 首次启动：安装前端依赖并构建..."
  (cd web && npm install --no-audit --no-fund && npm run build) \
    || echo "[Life Agent] 前端构建失败，仅启动 API（/api/docs）"
fi

echo "[Life Agent] 启动: http://localhost:8000"
exec "$PY" -m app
