import type { Card } from '../../api/types'

const tag = 'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium'

export default function WeatherCard({ card }: { card: Card }) {
  const p = card.payload
  const cur = p.current ?? {}
  const degraded = card.data_source === 'degraded'
  return (
    <div className="my-2 w-full max-w-md overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="flex items-center justify-between bg-gradient-to-r from-teal-600 to-cyan-600 px-4 py-3 text-white">
        <div>
          <div className="text-sm opacity-90">{p.city} · 今日天气</div>
          <div className="text-2xl font-semibold">{cur.temp_c}℃</div>
          <div className="text-xs opacity-90">
            体感 {cur.feels_like_c}℃ · {cur.condition}
          </div>
        </div>
        <div className="text-right text-xs leading-5 opacity-95">
          <div>降水概率 {cur.precip_prob_pct}%</div>
          <div>{cur.wind_dir}风 {cur.wind_kph} km/h</div>
          <div>湿度 {cur.humidity_pct}%</div>
          <div>UV {cur.uv_index} · AQI {cur.aqi}（{cur.aqi_level}）</div>
        </div>
      </div>

      {(p.indices ?? []).length > 0 && (
        <div className="grid grid-cols-4 gap-1.5 px-4 py-2.5">
          {(p.indices ?? []).map((ix: any) => (
            <div key={ix.type} className="rounded-lg bg-sky-50 px-2 py-1.5 text-center">
              <div className="text-[10px] text-gray-500">{ix.name.replace('指数', '')}</div>
              <div className="text-xs font-semibold text-sky-700">{ix.category}</div>
            </div>
          ))}
        </div>
      )}

      {(p.alerts ?? []).length > 0 && (
        <div className="bg-amber-50 px-4 py-2 text-xs text-amber-700">
          ⚠ {p.alerts.map((a: any) => a.text).join('；')}
        </div>
      )}

      {(p.daily_3d ?? []).length > 0 && (
        <div className="grid grid-cols-3 gap-2 px-4 py-3">
          {p.daily_3d.map((d: any) => (
            <div key={d.date_offset} className="rounded-lg bg-gray-50 p-2 text-center text-xs">
              <div className="text-gray-500">{d.date_offset === 0 ? '今天' : `+${d.date_offset} 天`}</div>
              <div className="mt-1 font-medium">{d.condition}</div>
              <div className="text-gray-600">{d.low_c}–{d.high_c}℃</div>
              <div className="text-gray-400">降水 {d.precip_prob_pct}%</div>
            </div>
          ))}
        </div>
      )}

      <div className="border-t border-gray-100 px-4 py-2 text-[11px] text-gray-400">
        数据来源：{degraded ? '已降级（数据源不可用）' : card.data_source === 'mock' ? 'mock 演示数据' : '真实数据源'} ·
        生成于 {new Date(card.generated_at).toLocaleTimeString('zh-CN')}
      </div>
    </div>
  )
}
