import type { Card } from '../../api/types'

const diffColor: Record<string, string> = {
  简单: 'bg-green-100 text-green-700',
  中等: 'bg-amber-100 text-amber-700',
  较难: 'bg-red-100 text-red-700',
}

export default function RecipeCard({ card }: { card: Card }) {
  const p = card.payload
  const degraded = card.data_source === 'degraded'
  const recipes = p.recipes ?? []
  return (
    <div className="my-2 w-full max-w-md overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="flex items-center justify-between bg-gradient-to-r from-orange-500 to-amber-500 px-4 py-3 text-white">
        <div>
          <div className="text-sm opacity-90">今日菜单</div>
          <div className="text-base font-semibold">{p.occasion_note || '家常菜'}</div>
        </div>
        <div className="text-right text-xs opacity-95">
          {recipes.length} 道菜
        </div>
      </div>

      {(p.avoid_applied ?? []).length > 0 && (
        <div className="bg-gray-50 px-4 py-2 text-xs text-gray-500">
          已按你的约束筛选：{p.avoid_applied.join('、')}
        </div>
      )}

      <div className="divide-y divide-gray-100">
        {recipes.map((r: any, i: number) => (
          <div key={i} className="px-4 py-3">
            <div className="flex items-center justify-between">
              <div className="font-medium text-gray-800">{r.name}</div>
              <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${diffColor[r.difficulty] ?? 'bg-gray-100 text-gray-600'}`}>
                {r.difficulty}
              </span>
            </div>
            <div className="mt-1 text-xs text-gray-500">
              ⏱ {r.total_minutes} 分钟 · 🔥 约 {r.kcal_per_serving} kcal
              {(r.taste_tags ?? []).length > 0 && ` · ${r.taste_tags.join(' / ')}`}
            </div>
            <div className="mt-1.5 text-xs text-gray-600">
              <span className="text-gray-400">食材：</span>
              {(r.ingredients ?? []).map((x: any) => `${x.name} ${x.amount}`).join('、')}
            </div>
            <div className="mt-1 text-xs leading-5 text-gray-500">{r.steps}</div>
          </div>
        ))}
      </div>

      <div className="border-t border-gray-100 px-4 py-2 text-[11px] text-gray-400">
        数据来源：{degraded ? '规则库筛选（未接模型）' : card.data_source === 'mock' ? 'mock 演示数据' : '真实数据源'} ·
        热量为估算值 · 生成于 {new Date(card.generated_at).toLocaleTimeString('zh-CN')}
      </div>
    </div>
  )
}
