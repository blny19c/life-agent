# Life Agent（生活智能体）

对话式生活助理：知道你在哪个城市、今天什么天气、你今天要做什么，据此给出**具体可执行**的建议——
穿什么、吃什么、几点出门、怎么去。

- 部署形态：局域网自用（前后端同端口），架构已为公网多用户预埋（全表 user_id、鉴权直通层）
- 模型：BYOK（自带密钥），支持 OpenAI 兼容协议 / Anthropic / Gemini
- 数据源：全 mock 起步，Provider 抽象层一键切真实 API（业务零改动）
- 详细分批变更见 `docs/CHANGELOG.md`，待办见 `docs/TODO.md`

## 快速开始

```cmd
cd /d D:\py\life-agent
set LIFE_AGENT_PYTHON=D:\anaconda\envs\yolo_pure\python.exe
scripts\start.bat
```

打开 http://localhost:8000。局域网其他设备访问 `http://<主机IP>:8000`，见 `docs/局域网访问说明.md`。

无密钥也能启动和使用：天气/穿搭/菜谱/餐厅/日程全部有 mock 或规则版兜底（卡片标 degraded）；
配好密钥后，穿搭与菜谱会按你的档案个性化生成。

## 架构总览

```
web/  React+TS+Vite+Tailwind   →  构建产物由后端静态托管（单端口 8000）
app/
  api/        REST + SSE（chat / conversations / settings / profile / schedule / context）
  core/
    agent/     AgentLoop（function calling 意图识别 → 工具循环 ≤5 步 → 汇总）+ 情景记忆
    gateway/   模型网关：base 契约 + openai_compatible / anthropic / gemini 适配器 + 注册表
    providers/ 第三方数据源抽象：weather / places / distance（接口+mock+real 空壳+注册表）
    tools/     声明式工具注册表（超时/重试/TTL 缓存/降级/模块开关）+ 7 个工具
    cards/     卡片契约（weather/outfit/recipe/restaurant/itinerary 的 JSON Schema）
  models/      SQLite(WAL) + SQLAlchemy，全表带 user_id
  services/    profile / schedule / holiday / crypto（DPAPI 密钥加密）
prompts/       每个能力一个 prompt 模板文件（orchestrator / outfit / recipe / profile_extract）
fixtures/      mock 数据（天气 4 场景 / 8 家餐厅 / 10 道菜谱 / 节假日表）
config/        default.yaml（端口、城市、provider.mode、模块开关、缓存 TTL…）
scripts/       一键启动 + 5 套回归测试
```

## 回归测试

```cmd
D:\anaconda\envs\yolo_pure\python.exe scripts\test_agent_loop.py   && echo 1
D:\anaconda\envs\yolo_pure\python.exe scripts\test_batch2.py       && echo 2
D:\anaconda\envs\yolo_pure\python.exe scripts\test_batch3.py       && echo 3
D:\anaconda\envs\yolo_pure\python.exe scripts\test_batch4.py       && echo 4
D:\anaconda\envs\yolo_pure\python.exe scripts\test_batch5.py       && echo 5
```

全部脚本可重复执行（自带测试数据清理）。

## 扩展指南（新需求不改核心链路）

**新增一个数据源**：`app/core/providers/<name>/base.py` 写 接口 + Mock + Real 空壳，
在 `providers/registry.py` 的 `_REGISTRY` 注册一行，`config/default.yaml` 加 `providers.<name>.mode`。
业务层只依赖接口与 `get_provider("<name>")`。

**新增一个能力（工具）**：
1. `app/core/tools/xxx_tool.py` 里 `registry.register(ToolSpec(...))`（input_schema / module / handler /
   timeout / fallback_text 必填）；
2. 需要卡片就在 `app/core/cards/schemas/` 加 `<type>.json` 并抄一份到 `docs/schemas/`，
   前端 `web/src/components/cards/` 加渲染器并注册进 `registry.tsx`；
3. 需要提示词就在 `prompts/` 加模板（不要在代码里拼字符串）；
4. `config/default.yaml` 的 `modules.mX` 开关控制启用/停用（关掉后工具自动从模型工具表里消失）。

**新增一个模型厂商**：`app/core/gateway/` 加适配器（实现 stream_chat / complete / test_connectivity，
事件协议见 base.py 注释），`registry.py` 的 `_GATEWAYS` 注册一行 + 预设填 base_url。参考 anthropic.py
（消息格式转换写法最全）。

## 关键设计决策

- **卡片双轨制**：天气/餐厅/行程卡由工具直出 JSON **原样透传**，模型只写解读文字——防止模型改写数值
  导致文案与卡片不一致；穿搭/菜谱卡由模型按 Schema 生成（三级降级链：JSON mode → 重试 → 规则版）。
- **营业状态/距离是纯函数**：`open_status_of()`、`mock_distance_km()` 可单测，mock/real 共用。
- **降级链**：无密钥 → 规则版（degraded 标记）；无网 → 可读错误文案；mode=real 未接入 → 指导接入的提示。
- **密钥安全**：Windows DPAPI 机器绑定加密，前端只回显后四位，日志脱敏。
