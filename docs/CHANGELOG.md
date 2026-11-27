# CHANGELOG

## 0.9.1 — 公网部署包（方案三阶段 3）

- deploy/ 目录：setup_server.sh（Ubuntu 一键初始化：venv+依赖+Caddy+systemd）、
  life-agent.service（开机自启）、Caddyfile（自动 HTTPS 反代）、env.production.example
  （生产变量模板：multi_user + 数据源 real + Key 占位）、README.md（分步操作手册）。
- 部署目标：106.55.129.155 / life1145134-agent.cn（Ubuntu 22.04 轻量）。
- DNS A 记录（@ 与 www → 106.55.129.155）由用户在 DNSPod 添加；备案通过后启用 Caddy 域名。
- 认证修复：auth 认证只拦 /api/*（页面与静态资源公开——此前 index.html 被 401 拦成黑屏）。
- 邀请码热更新：_consume_invite/_load_invite_codes 实时读写 yaml（绕过 lru 缓存），
  生成即生效无需重启；auth_api 模块级补 yaml import。

## 0.9.0 — 多用户公网化（阶段 1：邀请码多用户体系）

### 后端
- app/auth.py：pbkdf2 密码哈希 + HMAC 会话令牌（base64 编码以支持中文用户名过 header）
  + contextvar 请求级用户上下文。
- user_auth 表（username 唯一）；/api/auth/register（邀请码一次性，用后写回 yaml）/
  login / mode。
- main.py 认证中间件：multi_user 模式校验 Bearer 令牌并注入用户上下文，未登录 401；
  single_user 模式恒 local，**本地使用完全不受影响**。
- Config.user_id 优先读 contextvar → 全部业务代码（40+ 处 user_id 外键）零改动获得隔离。
- 新增 config.reload_config()（get_config + load_config 双层缓存同清）。

### 前端
- client.ts：令牌存储/自动附带 Authorization；401 → 弹登录框；错误 detail 解析。
- AuthModal：登录/注册（邀请码）双标签；App 启动按 /api/auth/mode 决定是否弹出。
- 设置页：账号区块（当前用户 + 退出登录，仅 multi 模式显示）。
- web/public/privacy.html 隐私政策页。

### 配套
- scripts/migrate_local_user.py：local 数据一键迁移到目标账号。
- scripts/gen_invite_codes.py：批量生成一次性邀请码。
- 公网切换：服务器 .env 加 LIFE_AGENT_AUTH__MODE=multi_user 即启用。

### 实测
- 双账号隔离：日程/档案/会话/记忆完全互不可见；邀请码一次性生效；错密码 401。
- 全量回归（single 模式）全绿。

## 0.8.1 — 0.8.0 实测修复（三问题）

1. **data_source bug（实锤）**：餐厅/商场/景点/天气/商场店铺工具的 payload 均未注入
   `_data_source` 键 → 卡片一律按 mock 渲染：👍👎 不出现、导航按钮走 alert 死链。
   已按 provider 模式注入（weather→weather.mode，places 类→places.mode）。
2. **冲突检测补链**：service/对话工具层本已正常；缺口在面板路径（静默入库）与模型转述。
   - A1 面板：create_event 返回 conflicts，前端"仍要保留吗？"二次确认（取消即删除）。
   - A2 提示词：工具结果含 ⚠️ 冲突警示行时必须原样转述，不得省略。
3. **记忆 vs 档案优先级**：提示词明确"档案显式设置优先级最高，矛盾以档案为准并提醒核对"；
   摘要器 prompt 注入档案摘要，指示档案已覆盖的信息不再重复提取。

## 0.8.0 — 生活智能体完善（A 档 + B 档七项）

### A1 生活指数全家桶
- 和风 indices/1d 多 type（运动/洗车/穿衣/钓鱼/紫外线/旅游）一次拉取，payload.indices。
- 对话摘要与天气卡新增生活指数区（四宫格）；穿搭建议可引用官方穿衣指数。

### A2 日程提醒 + 冲突检测 + 重复日程
- add_event 支持 repeat（none/weekly），list_events/list_week 对 weekly 展开虚拟实例。
- add_event 返回 conflicts（时间重叠检测，含 weekly 平移比对）；add_schedule_event 回显"⚠ 与「XX」时间冲突"。
- /api/context 新增 upcoming（未来 2 小时内开始的事件）→ 右栏"⏰ 即将到来"提醒块。

### A3 长期记忆
- memory_notes 表 + 服务：对话开始时节流检查（会话新增用户消息 ≥6 条）→ 轻任务模型
  （light 角色，默认本地）提取偏好/经历/约定 → 入库；失败静默。
- system prompt 注入 {{MEMORY}}（最近 10 条）；设置页新增"长期记忆"管理区（查看/删除）。
- 实测：6 条测试消息全部正确分类沉淀（偏好/经历/约定）。

### B1 出行方式偏好
- build_departures 加 pref_mode（档案 commute 字段）：偏好命中优先推荐，天气排除仍生效。

### B2 日程导出 ics
- GET /api/schedule/export.ics（未来 60 天，含 weekly 展开）；日程面板"导出日历"按钮。

### B3 数据自动备份
- 启动时 sqlite backup API 备份到 data/backups/，保留最近 10 份；失败不阻断启动。

### B4 卡片反馈闭环
- card_feedback 表 + POST/GET /api/settings/feedback；餐厅/商场/景点卡 👍/👎 按钮（real 模式）。
- 餐厅推荐自动过滤 👎 过的店。

## 0.7.1 — 检索能力增强（方案 1+4+2 全选）

- **组合检索**：`search_pois_multi`——多组 (types, keywords) 并发查询 + v3 place/text 全城
  关键字路（不再只盯 3km 半径）+ 合并去重 + 加权排序（有评分 → 评分高 → 距离近）。
  find_malls/find_attractions 意图拆解多关键词（景点：公园/旅游景点/广场三组并发）。
  配额代价：每次提问 3-5 次（原 1 次），日配额仍宽裕。
- **腾讯双源**：`_tencent_pois`（ws/place/v1/search，个人 5000 次/天），
  Key 未配置时优雅降级为仅高德。腾讯 WebService 无评分/营业时间（字段如实置空），
  其价值在扩召回。启用方式：注册腾讯位置服务 → .env 填 LIFE_AGENT_TENCENT_MAP_KEY。
- **展示增强**：餐厅/商场/景点三卡新增「📞 电话」按钮（高德已返回的电话字段）。
- 实测（中山）：商场召回扩到全城（含 2692m 的富逸城，旧逻辑 3km 半径漏掉），高分优先排序；
  景点多公园扩展（紫马岭/名树园/华侨公园等）。

## 0.7.0 — 商场与景点扩展（方案 B：专用工具）

- **find_malls**：附近购物中心（高德分类 060100，v3 深度数据：评分/营业时间/距离/导航）→ MallCard。
- **mall_shops**：商场内部店铺（v5 place/detail 的 children 父子 POI 二级查询）。
  ⚠ 数据覆盖度限制（实测）：高德室内 POI 主要覆盖一线城市大型商场，
  中山本地商场仅有停车场等附属子 POI——查询结果为空时如实提示，不冒充数据。
- **find_attractions**：附近公园/景点（分类 110000，v3 深度数据：评分/门票估算/开放时间）→ AttractionCard。
- Provider 层新增通用 `search_pois(city, types, keywords)`；餐厅 search_restaurants 保持独立实现防回归。
- envelope 注册 mall/attraction 卡片类型 + 对应 schema；前端 registry 注册两张新卡（粉/绿主题）。
- 编排提示词同步新增三个工具的调用规则。

## 0.6.0 — 第 6 批：真实数据源接入（和风天气 + 高德地图）

三个 Provider 的 real 实现全部落地（mock/real 配置一键切换，业务零改动）：

### weather（和风天气，免费订阅 1000次/天）
- 实时 + 3 天预报（带真实日期标签）+ 基础空气质量 + 气象预警 + GeoAPI 城市查询（7 天缓存）。
- 免费版无逐小时/降水概率：hourly 返回空、降水概率按降水量(mm)分档估算并在 payload.precip_source 标注。

### places（高德周边搜索，个人认证 100次/天 + 缓存）
- 城市中心（user.home_location 可覆盖）→ 周边搜索餐饮 POI，映射评分/人均/地址/距离。
- 营业时间：能解析出时段的走 open_status_of 判定，解析不到标 unknown（前端灰点），不冒充已知。
- nav_url 为高德真实导航链接（URI API），前端 real 模式下直接可点。

### distance（高德路径规划，各模式 5000次/天）
- 地理编码起点（家/城市中心）→ 目的地（日程地点文本），四条路径实测：
  步行/骑行/公交/驾车；打车费按驾车距离 × 常见费率估算并标注。
- (起,终) 结果缓存 1 小时；目的地无法解析时上层可读降级。

### 配套
- config/default.yaml：providers.*.real 配置齐 + user.home_location；.env.example 更新。
- scripts/test_real_providers.py：真实源验证脚本（无 Key 自动跳过）。
- 前端 RestaurantCard：unknown 灰点 / real 模式导航按钮可点 / 外卖按钮隐藏。

### 联调实测补充（11-14）

- 和风 2026 新版三大规则落地：专属 API Host（LIFE_AGENT_QWEATHER_API_HOST，GeoAPI 走 {host}/geo/v2）、
  v7 空气/预警接口已 Deprecated → 迁移 /airquality/v1 与 /weatheralert/v1（坐标定位，失败不致命降级）、
  免费版无降水概率按 mm 分档估算。
- 修复：config.py 补 .env 自动加载（原先不读）；补齐缺失的 places/distance 配置段；
  distance 城市键名修正（cfg.city）。
- 测试体系：全部回归脚本头部锁定 mock 模式（不随全局 real 配置波动），
  真实源验证独立在 test_real_providers.py（当前 7/7）。

### 实测修复（11-15，用户 v3 测试反馈）

1. **空气质量解析 bug**：和风新版 AQI 在 `indexes[]`（cn-mee 条目），原代码找旧字段拿不到 → 已适配。
2. **餐厅工具 KeyError**：real 模式新增的 unknown 营业状态未加进工具层两处映射字典 → 已补（⚪ 图标、
   排序按同档末位）；顺带修复工具层无条件覆盖真实导航链接的问题（provider 给了就保留）。
3. **plan_today_timeline 支持任意日期**：新增 date 参数（'明天'/'后天'/YYYY-MM-DD），未来日期时间轴
   基准为零点并守卫掉 00:00 缓冲；工具描述与编排提示词同步更新（"用户问某天直接调用，不要反问"）。
4. 问题 1（3 天预报）按用户决定接受现状；问题 5（陈述式日程）暂缓。

## 0.5.1 — 主模型手动切换（2026-11-10）

- 新增 `POST /api/settings/models/{id}/activate`：把任意一条配置设为主模型，
  其余 primary 自动停用（light 轻任务模型不受影响），切换立即生效无需重启。
- 设置页每个模型行新增「设为主模型」按钮（当前主模型不显示该按钮），启用徽标保留。
- 健壮性：模型配置密文损坏时 `get_model_by_role` 跳过该行并记日志，
  `feature-status` 不再因此 500（实测损坏行场景：可读降级为"模型未配置"）。

## 0.5.0 — 第 5 批：UI 打磨 + 全厂商适配 + 降级完善 + 文档（2026-10-30）

### 模型厂商补齐
- `gateway/anthropic.py`：Messages API 适配器（system 独立参数、tool_use/tool_result 转换、
  SSE input_json_delta 聚合、stop_reason→finish_reason 映射）。
- `gateway/gemini.py`：generativelanguage 原生协议（systemInstruction、functionDeclarations、
  functionCall/functionResponse 转换、Gemini 无 call id 自动合成）。
- 三家适配器统一 `transport` 注入点（httpx.MockTransport 可打桩）；`get_gateway(provider)` 按配置路由；
  设置页保存 anthropic/gemini 时 base_url 可留空自动填官方地址。
- AgentLoop 网关参数改为可选（None → 按 provider 自动选）；设置页连通测试按厂商路由。
- 测试：`test_batch5.py` 22 项（适配器消息转换/SSE 解析/事件映射 + 模块开关过滤 + real 空壳可读降级）。

### UI 打磨与响应式
- 消息操作：复制（含成功反馈）、重新生成（末条助手消息）。
- 工具状态标签对齐真实工具名（find_restaurants / add_schedule_event）。
- 输入区移动端安全区留白（iOS 底部不遮挡）。

### 文档收尾
- `README.md`（架构总览 / 快速开始 / 新增数据源·工具·卡片·厂商指南 / 关键设计决策）。
- `docs/验收清单.md`（需求书 §十 逐项对照 + 测试锚点）。

## 0.4.0 — 第 4 批：M5 日程导入与出行规划（2026-10-30）

### 日程导入（四种入口）
- `.ics` 解析（极简 VEVENT，UTC+8 转换、TZID 本地时间、全天事件、缺开始时间可读跳过）。
- `.csv`（表头自动映射 标题/开始/结束/地点/重要程度，UTF-8/GBK 自动识别，无年份补当年）。
- 纯文本粘贴逐行解析（时间段/单时间/明天/今天/日期前缀；"在/地点/@/去"提地点；
  "客户/重要"→重要度 3；口语时间词与"去"前缀标题清理）。
- 对话内 `add_schedule_event` 工具 + 手动新增表单。
- API：`GET /api/schedule?scope=today|week`、`POST /api/schedule`、`DELETE /{id}`、
  `POST /api/schedule/import/text`、`POST /api/schedule/import/file`（注意：text 与 file 拆成两个端点，
  FastAPI 单端点混 JSON body 与 multipart 会解析不到 body——踩过）。

### 规划输出
- `providers/distance/`：接口 + mock（地点对哈希出确定性距离 0.5–14km）+ real 空壳（附高德接入步骤）。
  六种方式（步行/骑行/公交/地铁/打车/自驾）速度/成本模型，超合理上限自动排除（3km 外无步行等）。
- `plan_today_timeline` 工具 → 行程卡：时间轴（日程 + 未过点的三餐窗口 + ≥60min 空闲插机动缓冲）
  + 出发倒推（事件时间 − 推荐方式耗时 − 缓冲[重要 30 分钟/普通 15]）。
- 天气联动：降水 ≥50% 或有雨 → 步行/骑行/自驾降权并标"天气原因不推荐"；≥33℃ 禁户外；风 ≥25kph 禁骑行。
- 行程卡契约 `schemas/itinerary.json`（timeline + departures 三级结构）。
- 右栏"今日日程"接真数据（/api/context today_events），左栏与右栏都有 📅 日程管理入口
  （列表/删除、手动新增、粘贴导入、文件上传）。

### 其他
- 项目已迁移至 `D://py//life-agent`。
- 测试：`scripts/test_batch4.py` 38 项断言全过（可重复执行）；四套回归全绿。

## 0.3.0 — 第 3 批：M4 饮食（2026-10-30）

### 菜谱推荐（recommend_recipes）
- 2–3 道家常菜卡：食材用量、步骤摘要、耗时、难度、口味标签、热量估算。
- 忌口/过敏硬排除（fixtures 池过滤 + 模型 prompt 双保险）、辣度、健康目标（减脂→低卡高纤，增肌→高蛋白，控糖→粗粮）联动。
- 降级链与穿搭一致：模型 JSON mode → 重试一次 → 规则库筛选（rule_recipes，degraded）。无密钥也有卡。
- 菜谱卡契约 `schemas/recipe.json`（avoid_applied 字段回显已生效约束）。

### 附近餐厅（find_restaurants）
- `providers/places/`：接口 + mock（fixtures/restaurants.json 8 家）+ real 空壳（附高德接入步骤）；业务零改动切换。
- **营业状态判定 `open_status_of()` 是纯函数**，支持跨午夜两种编码（end>1440 与 end<start）、午休闭店多区间；三态 open / closing_soon（<30 分钟）/ closed。16 个边界断言全过。
- 默认只推营业中（即将打烊排后），closed 可显式要求并标注 🔴；卡片含距离/评分/人均/营业时段/外卖/地址 + 合规提示。
- 餐厅卡契约 `schemas/restaurant.json`；契约文档补齐到 docs/schemas/（README + 4 份 JSON）。

### 其他
- 情景记忆支持 recipe / restaurant 去重摘要；orchestrator 提示词要求"饮食问题同时给菜谱与餐厅两条路"。
- 修复：rule_recipes 相对导入越顶、recipe schema 注释非法 JSON。
- 测试：`scripts/test_batch3.py` 35 项断言全过；第 1/2 批回归绿。

## 0.2.0 — 第 2 批：M1 档案 + M2 完整环境 + M3 穿搭（2026-10-30）

### M1 档案
- `app/services/profile_service.py`：14 个结构化字段（JSON 扩展位）+ 自由文本；导出/清空。
- `GET/PUT/DELETE /api/profile`、`/api/profile/fields`（字段定义驱动前端表单）、`/api/profile/export`。
- `update_profile` 工具：自然语言更新（profile_extract prompt → JSON 抽取 → 回写 → 回显确认）；无模型时可读降级。
- 前端 ProfileModal：字段驱动表单、导出 JSON、清空（二次确认）；档案摘要进右栏与对话上下文。

### M2 完整环境
- 工作日/周末/节假日判断（`services/holiday.py` + fixtures/holidays_2026.json 本地表，Provider 接口位预留）。
- orchestrator 上下文注入：档案摘要、最近推荐、节假日标签；`/api/context` 返回 day_label 与 profile_summary。

### M3 穿搭
- `recommend_outfit` 工具：天气+档案+场合 → 三级降级链（模型 JSON mode → 严格重试 → 规则版生成器）。
- 规则版（rule_outfit）保证无模型也有卡，weather_brief 与天气卡数值严格一致（测试覆盖）。
- OutfitCard：三档方案（推荐档高亮）、提醒（带伞/防晒/防风/防寒）、数据来源标注。
- 情景记忆：穿搭推荐写入 recommendation_log，"最近推荐"注入 prompt 防重复。
- 测试：`scripts/test_batch2.py` 15 项断言全过；`test_agent_loop.py` 兼容新网关接口。

## 0.1.0 — 第 1 批：骨架 + 对话主链路（全 mock）（2026-10-30）

### 后端
- FastAPI + SSE：`POST /api/chat` 流式对话（meta / delta / tool_status / card / error / done 事件）。
- Agent Loop：意图识别走 function calling，工具循环上限 5 步；工具结果卡片原样透传；无密钥时输出可读降级文案。
- Model Gateway：`openai_compatible` 适配器（OpenAI/DeepSeek/Kimi/通义/硅基流动/Ollama/vLLM 等 /v1/chat/completions 端点）；流式解析、连通性测试；anthropic/gemini 第 5 批补齐。
- 工具注册表：声明式 ToolSpec（schema/handler/超时/重试/TTL 缓存/降级/模块开关）；`get_weather` 已注册。
- Provider 抽象：weather mock（fixtures 4 场景：autumn/summer/winter/rain，可配置切换）+ real 空壳（附接入说明）；`provider.mode` 一键切换。
- 卡片契约：统一信封 + weather Schema（`app/core/cards/schemas/`）。
- 存储：SQLite WAL；users/conversations/messages/settings/model_configs/llm_logs/tool_logs 全表带 user_id；profiles/schedule_events/recommendation_log 建表先到位。
- 密钥安全：Windows DPAPI 加密（机器绑定），前端只回显后四位。
- API：会话 CRUD、设置（模型配置 CRUD + 连通测试 + feature-status）、今日上下文。

### 前端
- React 18 + TS + Vite + Tailwind，三段式布局（左栏 / 消息流 / 右侧上下文面板），窄屏抽屉化 + 面板折叠。
- 流式打字机输出、工具状态徽标、停止生成；卡片渲染器按 type 注册（WeatherCard 已实现）。
- 设置弹窗：厂商预设一键填表、密钥保存（仅回显后四位）、连通测试、城市修改。
- 首次引导条：未配密钥也能进主界面，明确提示缺什么。

### 已知限制
- anthropic/gemini 适配器未实装（设置页会拒绝）。
- 穿搭/菜谱/餐厅/行程卡未接入（第 2–4 批）。
- 本机 `httptools` 包损坏（9-15 事故遗留），启动固定 `http="h11"`。
- token 计数为估算值（3 字符/token）。

## 第 0 批（2026-10-30）
- 总体方案文档 `docs/方案_第0批.md`（架构 / 目录 / Loop / 契约 / mock 样例 / 分批计划）。
