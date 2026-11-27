// 右侧上下文面板：今日天气 / 城市 / 日程 / 档案摘要（AI 依据什么给建议）
import { useState } from 'react'
import { api } from '../../api/client'
import { useApp } from '../../stores/app'

export default function ContextPanel() {
  const { context, featureStatus, setScheduleOpen, refreshContext } = useApp()
  const [locating, setLocating] = useState(false)
  const [locMsg, setLocMsg] = useState('')

  const doLocate = () => {
    if (locating) return
    setLocating(true); setLocMsg('正在定位…')
    const done = (ok: boolean, msg: string) => {
      setLocating(false); setLocMsg(ok ? '' : msg)
      if (ok) refreshContext()
    }
    if (!navigator.geolocation) {
      api.locateByIp().then(() => done(true, '')).catch((e: any) => done(false, String(e.message || e).replace(/^\d+\s*/, '')))
      return
    }
    navigator.geolocation.getCurrentPosition(async (pos) => {
      try {
        const r = await api.locateByCoords(pos.coords.latitude, pos.coords.longitude)
        done(true, ''); console.log('定位成功:', r.location_text)
      } catch (e: any) { done(false, String(e.message || e).replace(/^\d+\s*/, '')) }
    }, async () => {
      // 用户拒绝授权或超时 → IP 兜底
      try { await api.locateByIp(); done(true, '') }
      catch (e: any) { done(false, String(e.message || e).replace(/^\d+\s*/, '')) }
    }, { timeout: 8000 })
  }
  if (!context) return null
  const w = context.weather?.payload
  return (
    <div className="h-full w-72 overflow-y-auto border-l border-gray-200 bg-white px-4 py-5">
      <div className="text-xs font-semibold uppercase tracking-wider text-gray-400">AI 正在依据</div>

      <div className="mt-3 rounded-xl bg-teal-50 p-3">
        <div className="flex items-center justify-between">
          <div className="text-xs text-teal-700">当前城市</div>
          <button onClick={doLocate} disabled={locating}
            className="rounded-lg border border-teal-200 px-2 py-0.5 text-[11px] text-teal-700 hover:bg-teal-100 disabled:opacity-40">
            {locating ? '定位中…' : '📍 定位我的位置'}
          </button>
        </div>
        <div className="text-lg font-semibold text-teal-800">{context.city}</div>
        <div className="mt-0.5 text-[11px] text-teal-600">{context.date} · {context.day_label || ''} · 自动定位或档案设置</div>
        {locMsg && <div className="mt-1 text-[11px] text-red-500">{locMsg}</div>}
      </div>

      {w ? (
        <div className="mt-3 rounded-xl border border-gray-200 p-3">
          <div className="text-xs text-gray-500">今日天气</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-xl font-semibold">{w.current.temp_c}℃</span>
            <span className="text-sm text-gray-500">{w.current.condition}</span>
          </div>
          <div className="mt-1 text-xs text-gray-500">
            体感 {w.current.feels_like_c}℃ · 降水 {w.current.precip_prob_pct}% · AQI {w.current.aqi}
          </div>
          {w.current && (
            <div className="mt-2 h-1 rounded bg-gradient-to-r from-cyan-400 to-teal-500" style={{
              width: `${Math.min(100, Math.max(5, (w.current.temp_c + 10) * 2))}%` }} />
          )}
        </div>
      ) : (
        <div className="mt-3 rounded-xl border border-dashed border-gray-300 p-3 text-xs text-gray-400">
          {context.weather_note || '天气数据不可用'}
        </div>
      )}

      {(context.upcoming ?? []).length > 0 && (
        <div className="mt-3 rounded-xl border border-amber-300 bg-amber-50 p-3">
          <div className="text-xs font-semibold text-amber-700">⏰ 即将到来（2 小时内）</div>
          <div className="mt-1.5 space-y-1">
            {(context.upcoming as any[]).map((u, i) => (
              <div key={i} className="flex items-center gap-2 text-xs">
                <span className="rounded bg-amber-200 px-1.5 py-0.5 font-semibold text-amber-800">
                  {u.minutes_left === 0 ? '现在' : `${u.minutes_left} 分钟后`}
                </span>
                <span className="min-w-0 flex-1 truncate text-amber-900">{u.title}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="mt-3 rounded-xl border border-gray-200 p-3">
        <div className="flex items-center justify-between">
          <div className="text-xs text-gray-500">今日日程</div>
          <button onClick={() => setScheduleOpen(true)}
            className="rounded-md px-1.5 py-0.5 text-[11px] text-indigo-600 hover:bg-indigo-50">📅 管理</button>
        </div>
        {(context.today_events ?? []).length === 0 ? (
          <div className="mt-1 text-sm text-gray-400">
            暂无日程 —— 左栏「📅 日程」可导入 ics / CSV / 粘贴文本，对话里说「帮我记一下 15:00 开会」也行
          </div>
        ) : (
          <div className="mt-1.5 space-y-1">
            {context.today_events.map((e: any) => (
              <div key={e.id} className="flex gap-2 text-xs">
                <span className="w-9 shrink-0 font-medium text-gray-500">{e.starts_at?.slice(11, 16)}</span>
                <span className="min-w-0 flex-1 truncate text-gray-700">
                  {e.title}
                  {e.importance >= 3 && <span className="ml-1 text-red-500">!</span>}
                </span>
                {e.location && <span className="max-w-[70px] truncate text-gray-400">@{e.location}</span>}
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="mt-3 rounded-xl border border-gray-200 p-3">
        <div className="text-xs text-gray-500">个人档案</div>
        {context.profile_summary ? (
          <div className="mt-1 line-clamp-3 text-xs leading-5 text-gray-600">{context.profile_summary}</div>
        ) : (
          <div className="mt-1 text-sm text-gray-400">
            未建档 —— 左栏「👤 个人档案」填写后，穿搭与饮食建议会更懂你
          </div>
        )}
      </div>

      {featureStatus && !featureStatus.chat_enabled && (
        <div className="mt-4 rounded-xl bg-amber-50 p-3 text-xs leading-5 text-amber-700">
          {featureStatus.missing.map((m: string) => <div key={m}>⚠ {m}</div>)}
        </div>
      )}

      <div className="mt-4 text-[11px] leading-5 text-gray-400">
        隐私说明：仅城市级定位；档案与密钥本地存储，可在设置中导出或清除。
      </div>
    </div>
  )
}
