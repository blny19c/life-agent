// 景点卡：公园/景点列表（评分/门票/开放时间/距离/导航）
import type { Card } from '../../api/types'
import FeedbackButtons from './FeedbackButtons'

const statusStyle: Record<string, { dot: string; badge: string }> = {
  open: { dot: 'bg-green-500', badge: 'bg-green-100 text-green-700' },
  closing_soon: { dot: 'bg-amber-500', badge: 'bg-amber-100 text-amber-700' },
  closed: { dot: 'bg-gray-400', badge: 'bg-gray-100 text-gray-500' },
  unknown: { dot: 'bg-gray-300', badge: 'bg-gray-100 text-gray-400' },
}

export default function AttractionCard({ card }: { card: Card }) {
  const p = card.payload
  const attractions = p.attractions ?? []
  return (
    <div className="my-2 w-full max-w-md overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="bg-gradient-to-r from-emerald-600 to-teal-600 px-4 py-3 text-white">
        <div className="text-sm opacity-90">{p.city} · 截至 {p.queried_at}</div>
        <div className="text-base font-semibold">附近公园/景点 {attractions.length} 个</div>
      </div>

      {attractions.length === 0 ? (
        <div className="px-4 py-5 text-center text-sm text-gray-400">
          附近暂时没找到公园/景点
        </div>
      ) : (
        <div className="divide-y divide-gray-100">
          {attractions.map((a: any) => {
            const st = statusStyle[a.open_status] ?? statusStyle.unknown
            return (
              <div key={a.id} className="px-4 py-3">
                <div className="flex items-center justify-between">
                  <div className="font-medium text-gray-800">
                    {a.name}
                    <span className={`ml-1.5 inline-flex items-center rounded px-1.5 py-0.5 text-[10px] ${st.badge}`}>
                      <span className={`mr-1 h-1.5 w-1.5 rounded-full ${st.dot}`} />
                      {a.open_status_text}
                    </span>
                  </div>
                  <div className="text-xs text-gray-500">{a.distance_m} m</div>
                </div>
                <div className="mt-1 text-xs text-gray-500">
                  {a.rating > 0 && <span className="mr-2">⭐ {a.rating} 分</span>}
                  <span className="mr-2">🎟 {a.avg_price > 0 ? `门票约 ¥${a.avg_price}` : '免费/未提供'}</span>
                  {a.hours_text !== '数据源未提供' ? a.hours_text : '开放时间未知'}
                </div>
                {a.tags?.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1">
                    {a.tags.map((tag: string) => (
                      <span key={tag} className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] text-emerald-700">
                        {tag}
                      </span>
                    ))}
                  </div>
                )}
                <div className="mt-1 flex items-center justify-between">
                  <div className="truncate text-[11px] text-gray-400">{a.address}</div>
                  <div className="flex shrink-0 gap-1.5">
                  {a.phone && (
                    <a href={`tel:${a.phone}`}
                       className="rounded-lg border border-teal-200 px-2.5 py-1 text-xs text-teal-600 hover:bg-teal-50">
                      📞 电话
                    </a>
                  )}
                  {card.data_source === 'real' && (
                    <FeedbackButtons cardType="attraction" refName={a.name} />
                  )}
                  {a.nav_url && card.data_source === 'real' && (
                    <a href={a.nav_url} target="_blank" rel="noreferrer"
                       className="shrink-0 rounded-lg border border-emerald-200 px-2.5 py-1 text-xs text-emerald-600 hover:bg-emerald-50">
                      导航
                    </a>
                  )}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {p.note && (
        <div className="border-t border-gray-100 px-4 py-2 text-[11px] text-gray-400">
          {p.note}
        </div>
      )}
    </div>
  )
}
