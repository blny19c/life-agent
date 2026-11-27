import type { Card } from '../../api/types'
import FeedbackButtons from './FeedbackButtons'

const statusStyle: Record<string, { dot: string; badge: string }> = {
  open: { dot: 'bg-green-500', badge: 'bg-green-100 text-green-700' },
  closing_soon: { dot: 'bg-amber-500', badge: 'bg-amber-100 text-amber-700' },
  closed: { dot: 'bg-gray-400', badge: 'bg-gray-100 text-gray-500' },
  unknown: { dot: 'bg-gray-300', badge: 'bg-gray-100 text-gray-400' },
}

export default function RestaurantCard({ card }: { card: Card }) {
  const p = card.payload
  const degraded = card.data_source === 'degraded'
  const rows = p.restaurants ?? []
  return (
    <div className="my-2 w-full max-w-md overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="flex items-center justify-between bg-gradient-to-r from-rose-500 to-pink-500 px-4 py-3 text-white">
        <div>
          <div className="text-sm opacity-90">{p.city} · 附近餐饮</div>
          <div className="text-base font-semibold">截至 {p.queried_at} 的营业状态</div>
        </div>
        <div className="text-right text-xs opacity-95">{rows.length} 家</div>
      </div>

      <div className="divide-y divide-gray-100">
        {rows.map((r: any) => {
          const st = statusStyle[r.open_status] ?? statusStyle.closed
          return (
            <div key={r.id} className="px-4 py-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className={`inline-block h-2.5 w-2.5 rounded-full ${st.dot}`} />
                  <span className={`font-medium ${r.open_status === 'closed' ? 'text-gray-400' : 'text-gray-800'}`}>
                    {r.name}
                  </span>
                  <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${st.badge}`}>
                    {r.open_status_text}
                  </span>
                </div>
                <span className="text-xs text-amber-600">★ {r.rating}</span>
              </div>
              <div className="mt-1 text-xs text-gray-500">
                {r.cuisine} · {r.distance_m}m · 人均 ¥{r.avg_price}
                {r.delivery ? ' · 可外卖' : ''} · {r.hours_text}
              </div>
              <div className="mt-1 flex items-center justify-between">
                <div className="text-xs text-gray-400">{r.address}</div>
                <div className="flex gap-2">
                  {r.nav_url && card.data_source === 'real' ? (
                    <a href={r.nav_url} target="_blank" rel="noreferrer"
                       className="rounded-lg border border-rose-200 px-2.5 py-1 text-xs text-rose-600 hover:bg-rose-50">
                      导航
                    </a>
                  ) : (
                    <button
                      onClick={() => alert('导航功能待接入真实地图数据源')}
                      className="rounded-lg border border-rose-200 px-2.5 py-1 text-xs text-rose-600 hover:bg-rose-50">
                      导航
                    </button>
                  )}
                  {r.phone && (
                    <a href={`tel:${r.phone}`}
                       className="rounded-lg border border-teal-200 px-2.5 py-1 text-xs text-teal-600 hover:bg-teal-50">
                      📞 电话
                    </a>
                  )}
                  {card.data_source === 'real' && (
                    <FeedbackButtons cardType="restaurant" refName={r.name} />
                  )}
                  {r.delivery && card.data_source !== 'real' && (
                    <button
                      onClick={() => alert('外卖跳转待接入真实数据源')}
                      className="rounded-lg border border-gray-200 px-2.5 py-1 text-xs text-gray-600 hover:bg-gray-50">
                      外卖
                    </button>
                  )}
                </div>
              </div>
            </div>
          )
        })}
        {rows.length === 0 && (
          <div className="px-4 py-6 text-center text-sm text-gray-400">
            附近暂时没有营业中的餐饮
          </div>
        )}
      </div>

      <div className="border-t border-gray-100 px-4 py-2 text-[11px] text-gray-400">
        信息来自第三方数据源，营业状态可能变化，出行前建议电话确认 ·
        {degraded ? ' 已降级' : card.data_source === 'mock' ? ' mock 演示数据' : ''}
      </div>
    </div>
  )
}
