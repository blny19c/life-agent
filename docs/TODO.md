# TODO

## 第 2 批：M1 档案 + M2 完整环境 + M3 穿搭（已完成 2026-10-30）
- [x] 档案页：结构化字段 + 自由文本；导出/删除
- [x] 自然语言更新档案（update_profile 工具 + profile_extract prompt + 回显确认）
- [x] profile_summary 注入 orchestrator 上下文与右栏面板
- [x] 工作日/节假日判断
- [x] `recommend_outfit` 工具：模型结构化输出（function calling → JSON mode → 纯文本三级降级）
- [x] OutfitCard 渲染器：三档方案 + 提醒（带伞/防晒/防风）
- [x] 情景记忆接入：穿搭推荐写入 recommendation_log 并注入"最近推荐"

## 第 3 批：M4 饮食（已完成 2026-10-30）
- [x] fixtures/restaurants.json（8 家，覆盖跨午夜两种编码/午休闭店/closing_soon 边界）+ 营业状态判定（纯函数，16 断言）
- [x] places provider（mock + real 空壳）+ `find_restaurants` 工具
- [x] `recommend_recipes` 工具（忌口/目标联动 + 规则版兜底）+ RecipeCard / RestaurantCard 渲染器

## 第 4 批：M5 日程（已完成 2026-10-30）
- [x] ics / CSV / 纯文本粘贴 / 手动新增导入
- [x] `plan_today_timeline`（含出发倒推；distance provider mock）
- [x] ItineraryCard 渲染器；天气联动（雨天优先打车）

## 第 5 批：打磨（已完成 2026-10-30）
- [x] anthropic / gemini 适配器（MockTransport 回归 20 项）
- [x] 响应式细化（安全区留白；真机手感待实测）
- [x] 消息复制 / 重新生成；README + 验收清单
- [ ] 断网/超时降级全覆盖自查
- [ ] 《局域网访问说明》文档
- [ ] 重新生成 / 复制按钮；对话按日期分组

## 第 6 批（只留接口）
- [ ] 真实天气/地图 API 接入文档与 real.py 实现
- [ ] 多用户 + 真实鉴权
