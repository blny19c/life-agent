import type { Card } from '../../api/types'

const KIND_ICON: Record<string, string> = {
  umbrella: '☂', sunscreen: '☀', wind: '💨', cold: '❄',
}

const TIER_META = [
  { key: 'conservative', label: '保守方案', desc: '多一层，最稳妥' },
  { key: 'recommended', label: '推荐方案', desc: '最平衡' },
  { key: 'adventurous', label: '冒险方案', desc: '少一层，大胆些' },
]

function Tier({ name, tier, highlight }: { name: string; tier: any; highlight: boolean }) {
  const items = tier.items || {}
  const acc: string[] = items.accessories || []
  return (
    <div className={`rounded-xl p-3 ${highlight ? 'bg-teal-50 ring-1 ring-teal-200' : 'bg-gray-50'}`}>
      <div className="flex items-baseline justify-between">
        <span className={`text-sm font-semibold ${highlight ? 'text-teal-700' : 'text-gray-700'}`}>
          {name}{highlight && <span className="ml-1.5 rounded-full bg-teal-600 px-1.5 py-0.5 text-[10px] font-medium text-white">平衡之选</span>}
        </span>
        <span className="text-[11px] text-gray-400">{tier.temp_fit}</span>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-1.5 text-xs text-gray-700">
        <span>上衣：{items.top}</span>
        <span>外套：{items.outer}</span>
        <span>下装：{items.bottom}</span>
        <span>鞋：{items.shoes}</span>
      </div>
      {acc.length > 0 && (
        <div className="mt-1.5 text-xs text-gray-500">配饰：{acc.join('、')}</div>
      )}
      <div className="mt-1.5 text-[11px] leading-4 text-gray-400">{tier.reason}</div>
    </div>
  )
}

export default function OutfitCard({ card }: { card: Card }) {
  const p = card.payload
  const wb = p.weather_brief || {}
  const range = wb.temp_range_c || []
  return (
    <div className="my-2 w-full max-w-md overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="flex items-center justify-between border-b border-gray-100 px-4 py-3">
        <div>
          <div className="text-sm font-semibold text-gray-800">今日穿搭 · {p.occasion}</div>
          <div className="mt-0.5 text-xs text-gray-500">
            {p.city} · {range[0]}–{range[1]}℃ · 体感 {wb.feels_like_c}℃ · {wb.condition}
          </div>
        </div>
        <div className="text-right text-[11px] text-gray-400">
          降水 {wb.precip_prob_pct}%
        </div>
      </div>

      {(p.reminders ?? []).length > 0 && (
        <div className="space-y-1 px-4 pt-2.5">
          {p.reminders.map((r: any, i: number) => (
            <div key={i} className="rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs text-amber-700">
              {KIND_ICON[r.kind] || '⚠'} {r.text}
            </div>
          ))}
        </div>
      )}

      <div className="space-y-2 p-3">
        {TIER_META.map((m) => (
          p.tiers?.[m.key]
            ? <Tier key={m.key} name={m.label} tier={p.tiers[m.key]} highlight={m.key === 'recommended'} />
            : null
        ))}
      </div>

      <div className="border-t border-gray-100 px-4 py-2 text-[11px] text-gray-400">
        数据来源：{card.data_source === 'degraded' ? '规则版（模型未就绪）' : 'AI 生成 · 基于 mock 天气'} ·
        生成于 {new Date(card.generated_at).toLocaleTimeString('zh-CN')}
      </div>
    </div>
  )
}
