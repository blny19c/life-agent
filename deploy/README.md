# Life Agent 服务器部署手册（Ubuntu 22.04）

> 前提核对（三样都有才继续）：
> ① 服务器 106.55.129.155 可 SSH 登录；② 防火墙已放行 22/80/443；
> ③ 备案已通过（备案前域名访问会被腾讯云拦截，可先完成步骤 1-5 用 IP 内测）。

---

## 步骤 1：上传项目到服务器

在你本地电脑（PowerShell，cd 到 D:\py）执行：

```powershell
# 打包（排除不需要的目录）
tar -czf life-agent.tar.gz --exclude=life-agent/data --exclude=life-agent/web/node_modules --exclude=life-agent/.git life-agent
# 上传（输服务器密码）
scp life-agent.tar.gz root@106.55.129.155:/opt/
```

服务器上（腾讯云控制台「登录」也可，网页终端）：

```bash
cd /opt && tar -xzf life-agent.tar.gz && mv life-agent /opt/life-agent && rm life-agent.tar.gz
```

## 步骤 2：一键初始化

```bash
cd /opt/life-agent/deploy
sudo bash setup_server.sh
```

脚本自动完成：系统依赖 → Python venv + pip 依赖 → 前端构建产物确认 → Caddy 安装 → systemd 服务注册并启动。

## 步骤 3：配置生产环境变量

```bash
cd /opt/life-agent
cp deploy/env.production.example .env
nano .env     # 或 vi；按文件内注释填写，确认 AUTH 模式为 multi_user
```

必填项只有 `LIFE_AGENT_AUTH__MODE=multi_user`（已预填）；模型 Key 由用户在网页设置页各自填写，服务器不配也行。

## 步骤 4：注册你的账号 + 迁移本地数据（可选）

```bash
# 浏览器打开 http://106.55.129.155 → 注册（此时还没加 DNS，用 IP 访问）
# 生成邀请码
python3 scripts/gen_invite_codes.py 10
# （可选）把你本地电脑的 data/life_agent.db 上传覆盖服务器的 data/life_agent.db
# 然后在服务器上把 local 数据归到你的账号：
python3 scripts/migrate_local_user.py 你的用户名
sudo systemctl restart life-agent
```

## 步骤 5：域名解析（备案通过后）

腾讯云控制台 → 「DNS 解析 DNSPod」→ 你的域名 → 添加记录：

| 主机记录 | 记录类型 | 记录值 | TTL |
|---------|---------|--------|-----|
| @ | A | 106.55.129.155 | 600 |
| www | A | 106.55.129.155 | 600 |

## 步骤 6：启动域名访问（自动 HTTPS）

```bash
sudo cp /opt/life-agent/deploy/Caddyfile /etc/caddy/Caddyfile
sudo systemctl reload caddy
# 验证
curl -I https://life1145134-agent.cn
```

Caddy 首次收到域名请求会自动向 Let's Encrypt 签发证书（要求解析已生效 + 80/443 可达）。

## 步骤 7：发邀请码给朋友

```bash
python3 scripts/gen_invite_codes.py 10
```

朋友微信里打开 `https://life1145134-agent.cn` → 注册 → 设置页填自己的模型 Key（DeepSeek/智谱等任选）→ 开始使用。

---

## 常用运维命令

```bash
sudo systemctl status life-agent     # 服务状态
sudo journalctl -u life-agent -f     # 看实时日志
sudo systemctl restart life-agent    # 重启
ls /opt/life-agent/data/backups/     # 启动自动备份（保留 10 份）
```

## 故障排查

| 现象 | 排查 |
|------|------|
| 打不开页面 | `systemctl status life-agent`；防火墙 80/443 是否放行 |
| 域名打不开但 IP 可以 | 解析未生效（`ping life1145134-agent.cn`）或备案未通过 |
| 登录后一直弹登录框 | `.env` 是否 `LIFE_AGENT_AUTH__MODE=multi_user`；服务器与浏览器时间是否准确 |
| AI 不回复 | 用户未在设置页配置模型 Key（服务器无 Ollama） |
