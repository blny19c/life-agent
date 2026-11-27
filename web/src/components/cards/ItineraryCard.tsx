import type { Card } from '../../api/types'

const kindIcon: Record<string, string> = { event: '📌', meal: '🍚', buffer: '☕' }
const kindText: Record<string, string> = { event: '日程', meal: '用餐', buffer: '机动' }

export default function ItineraryCard({ card }: { card: Card }) {
  const p = card.payload
  const timeline = p.timeline ?? []
  const departures = p.departures ?? []
  // 标题按目标日期动态显示：今天 → 今日，明天 → 明日，其他日期显示 MM-DD
  const dayLabel: string = p.date_label
    ?? (p.date === new Date().toISOString().slice(0, 10) ? '今日' : p.date ?? '')
  const emptyHint = timeline.length === 0
    ? `${dayLabel === '今日' ? '今天' : dayLabel}还没有日程 —— 对话里说「帮我记一下 15:00 开会」，或到日程面板导入`
    : ''
  return (
    <div className="my-2 w-full max-w-md overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="flex items-center justify-between bg-gradient-to-r from-indigo-600 to-violet-600 px-4 py-3 text-white">
        <div>
          <div className="text-sm opacity-90">{p.city} · {p.date}</div>
          <div className="text-base font-semibold">{dayLabel}时间轴</div>
        </div>
        <div className="text-right text-xs opacity-95">{timeline.length} 项</div>
      </div>

      {timeline.length === 0 ? (
        <div className="px-4 py-5 text-center text-sm text-gray-400">
          {emptyHint}
        </div>
      ) : (
        <div className="px-4 py-3">
          {timeline.map((t: any, i: number) => (
            <div key={i} className="flex gap-3 py-1.5">
              <div className="w-11 shrink-0 pt-0.5 text-xs font-medium text-gray-500">{t.time}</div>
              <div className="min-w-0 flex-1 border-b border-dashed border-gray-100 pb-1.5">
                <div className="text-sm text-gray-800">
                  {kindIcon[t.kind] ?? '•'} {t.title}
                  {t.kind !== 'event' && (
                    <span className="ml-1.5 rounded bg-gray-100 px-1.5 py-0.5 text-[10px] text-gray-500">
                      {kindText[t.kind] ?? t.kind}
                    </span>
                  )}
                  {t.kind === 'event' && t.importance >= 3 && (
                    <span className="ml-1.5 rounded bg-red-50 px-1.5 py-0.5 text-[10px] text-red-600">重要</span>
                  )}
                </div>
                {t.location && <div className="text-xs text-gray-400">@ {t.location}</div>}
              </div>
            </div>
          ))}
        </div>
      )}

      {departures.length > 0 && (
        <div className="border-t border-gray-100 bg-gray-50 px-4 py-3">
          <div className="text-xs font-semibold text-gray-600">出发建议</div>
          {departures.map((d: any, i: number) => {
            const best = d.options.find((o: any) => o.recommended)
            return (
              <div key={i} className="mt-2 rounded-xl bg-white p-2.5 shadow-sm">
                <div className="text-sm font-medium text-gray-800">
                  「{d.event_title}」{d.starts_at} 开始
                </div>
                {best && (
                  <div className="mt-0.5 text-xs text-gray-600">
                    建议 <span className="font-semibold text-indigo-600">{d.suggested_departure}</span> 出发 ·
                    {best.mode} 约 {best.minutes} 分钟（¥{best.cost_yuan}）· 含 {d.buffer_minutes} 分钟缓冲
                  </div>
                )}
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {d.options.map((o: any) => (
                    <span key={o.mode}
                      className={`rounded-full px-2 py-0.5 text-[10px] ${o.recommended
                        ? 'bg-indigo-50 text-indigo-700'
                        : 'bg-gray-100 text-gray-400 line-through'}`}>
                      {o.mode} {o.minutes}′ ¥{o.cost_yuan}
                    </span>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      )}

      {p.weather_note && (
        <div className="border-t border-gray-100 bg-amber-50 px-4 py-2 text-xs text-amber-700">
          🌦 {p.weather_note}
        </div>
      )}
      <div className="border-t border-gray-100 px-4 py-2 text-[11px] text-gray-400">
        生成于 {new Date(card.generated_at).toLocaleTimeString('zh-CN')}
      </div>
    </div>
  )
}
