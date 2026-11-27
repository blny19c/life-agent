// 卡片反馈按钮：点击后高亮选中态，明确告知"已反馈"
import { useState } from 'react'
import { api } from '../../api/client'

export default function FeedbackButtons({ cardType, refName }:
  { cardType: string; refName: string }) {
  const [verdict, setVerdict] = useState<'up' | 'down' | null>(null)

  const send = (v: 'up' | 'down') => {
    if (verdict === v) {
      // 再次点击已选中的按钮 = 取消反馈
      setVerdict(null)
      api.clearFeedback(cardType, refName).catch(() => setVerdict(v))
      return
    }
    setVerdict(v)   // 乐观更新：立即高亮，失败静默回退
    api.sendFeedback({ card_type: cardType, ref_name: refName, verdict: v })
      .catch(() => setVerdict(null))
  }

  const base = 'rounded-lg border px-2.5 py-1 text-xs transition'
  return (
    <div className="flex items-center gap-1">
      {verdict ? (
        <span className="text-[10px] text-gray-400">
          {verdict === 'up' ? '已记录：喜欢 ✓' : '已记录：不合适 ✓'}（再点一次可取消）
        </span>
      ) : null}
      <button title="推荐得不错"
        onClick={() => send('up')}
        className={verdict === 'up'
          ? `${base} border-green-500 bg-green-50 font-semibold text-green-700`
          : `${base} border-gray-200 text-gray-400 hover:bg-green-50 hover:text-green-600`}>
        👍
      </button>
      <button title="不合适"
        onClick={() => send('down')}
        className={verdict === 'down'
          ? `${base} border-red-500 bg-red-50 font-semibold text-red-700`
          : `${base} border-gray-200 text-gray-400 hover:bg-red-50 hover:text-red-500`}>
        👎
      </button>
    </div>
  )
}
