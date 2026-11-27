// 商场卡：购物中心列表（评分/营业状态/距离/导航），可追加内部店铺提示
import type { Card } from '../../api/types'
import FeedbackButtons from './FeedbackButtons'

const statusStyle: Record<string, { dot: string; badge: string }> = {
  open: { dot: 'bg-green-500', badge: 'bg-green-100 text-green-700' },
  closing_soon: { dot: 'bg-amber-500', badge: 'bg-amber-100 text-amber-700' },
  closed: { dot: 'bg-gray-400', badge: 'bg-gray-100 text-gray-500' },
  unknown: { dot: 'bg-gray-300', badge: 'bg-gray-100 text-gray-400' },
}

export default function MallCard({ card }: { card: Card }) {
  const p = card.payload
  const malls = p.malls ?? []
  return (
    <div className="my-2 w-full max-w-md overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="bg-gradient-to-r from-fuchsia-600 to-pink-600 px-4 py-3 text-white">
        <div className="text-sm opacity-90">{p.city} · 截至 {p.queried_at}</div>
        <div className="text-base font-semibold">附近购物中心 {malls.length} 家</div>
      </div>

      {malls.length === 0 ? (
        <div className="px-4 py-5 text-center text-sm text-gray-400">
          附近暂时没找到购物中心
        </div>
      ) : (
        <div className="divide-y divide-gray-100">
          {malls.map((m: any) => {
            const st = statusStyle[m.open_status] ?? statusStyle.unknown
            return (
              <div key={m.id} className="px-4 py-3">
                <div className="flex items-center justify-between">
                  <div className="font-medium text-gray-800">
                    {m.name}
                    <span className={`ml-1.5 inline-flex items-center rounded px-1.5 py-0.5 text-[10px] ${st.badge}`}>
                      <span className={`mr-1 h-1.5 w-1.5 rounded-full ${st.dot}`} />
                      {m.open_status_text}
                    </span>
                  </div>
                  <div className="text-xs text-gray-500">{m.distance_m} m</div>
                </div>
                <div className="mt-1 text-xs text-gray-500">
                  {m.rating > 0 && <span className="mr-2">⭐ {m.rating} 分</span>}
                  {m.hours_text !== '数据源未提供' ? m.hours_text : '营业时间未知'}
                </div>
                <div className="mt-1 flex items-center justify-between">
                  <div className="truncate text-[11px] text-gray-400">{m.address}</div>
                  <div className="flex shrink-0 gap-1.5">
                  {m.phone && (
                    <a href={`tel:${m.phone}`}
                       className="rounded-lg border border-teal-200 px-2.5 py-1 text-xs text-teal-600 hover:bg-teal-50">
                      📞 电话
                    </a>
                  )}
                  {card.data_source === 'real' && (
                    <FeedbackButtons cardType="mall" refName={m.name} />
                  )}
                  {m.nav_url && card.data_source === 'real' && (
                    <a href={m.nav_url} target="_blank" rel="noreferrer"
                       className="rounded-lg border border-fuchsia-200 px-2.5 py-1 text-xs text-fuchsia-600 hover:bg-fuchsia-50">
                      导航
                    </a>
                  )}
                  </div>
                </div>
                <div className="mt-1 text-[10px] text-gray-400">
                  想看里面有什么店：对话里说「{m.name}里有什么店」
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
