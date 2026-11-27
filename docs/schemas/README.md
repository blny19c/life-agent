# 卡片契约说明

四类 JSON 文件与 `app/core/cards/schemas/` 同步（该目录是单一事实源，此处为对外文档副本）。

统一信封：

```json
{
  "type": "weather | outfit | recipe | restaurant | itinerary",
  "schema_version": "1.0",
  "data_source": "mock | real | degraded",
  "generated_at": "ISO8601",
  "payload": { ... 见对应 json ... }
}
```

前端渲染规则：按 `type` 注册渲染器（`web/src/components/cards/registry.tsx`）；`data_source=degraded` 时卡片头部需提示降级。
