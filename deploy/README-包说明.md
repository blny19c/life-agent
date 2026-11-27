# Life Agent 公网部署包（Ubuntu 22.04 + Caddy 自动 HTTPS）

> 目标服务器：106.55.129.155（Ubuntu 22.04，腾讯云轻量）
> 域名：life1145134-agent.cn（A 记录 → 上述 IP）
> 本目录随项目一起上传到服务器 /opt/life-agent 后，按 README.md 执行。

## 文件清单

- `setup_server.sh` —— 服务器一键初始化（系统依赖 + Python 环境 + Caddy + systemd 服务）
- `Caddyfile` —— 反向代理配置（80/443 自动签 Let's Encrypt 证书，转发到本机 8000）
- `life-agent.service` —— systemd 服务单元（开机自启、崩溃自动重启）
- `env.production.example` —— 生产环境变量模板（复制为项目根目录 `.env` 后填写）
- `README.md` —— 分步操作手册（先看这个）
