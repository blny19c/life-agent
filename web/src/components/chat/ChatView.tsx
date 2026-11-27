// 中间主区：消息流 + 输入框（流式 / 工具状态 / 卡片）
import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { useApp } from '../../stores/app'
import CardBlock from '../cards/registry'

const TOOL_LABELS: Record<string, string> = {
  get_weather: '正在查询天气',
  recommend_outfit: '正在搭配穿搭',
  recommend_recipes: '正在挑选菜谱',
  find_restaurants: '正在检索附近餐厅',
  plan_today_timeline: '正在规划今日时间轴',
  add_schedule_event: '正在添加日程',
  update_profile: '正在更新档案',
}

function ToolChip({ name, status }: { name: string; status: string }) {
  const label = TOOL_LABELS[name] || name
  const color =
    status === 'running' ? 'text-teal-600' :
    status === 'done' ? 'text-gray-400' : 'text-red-500'
  const icon = status === 'running' ? '⏳' : status === 'done' ? '✓' : '✗'
  return (
    <span className={`mr-2 inline-flex items-center gap-1 rounded-full bg-gray-100 px-2.5 py-1 text-xs ${color}`}>
      {icon} {label}{status === 'running' ? '…' : ''}
    </span>
  )
}

function MessageBubble({ msg, isLast }: { msg: any; isLast: boolean }) {
  const isUser = msg.role === 'user'
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(msg.content)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch { /* 剪贴板不可用（非安全上下文）时静默 */ }
  }
  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-teal-600 px-4 py-2.5 text-sm text-white shadow-sm">
          {msg.content}
        </div>
      </div>
    )
  }
  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] space-y-2">
        {(msg.toolStatuses ?? []).map((t: any, i: number) => (
          <div key={i}><ToolChip name={t.name} status={t.status} /></div>
        ))}
        {msg.cards?.map((c: any, i: number) => <CardBlock key={i} card={c} />)}
        {msg.content && (
          <div className={`rounded-2xl rounded-bl-sm bg-white px-4 py-3 text-sm shadow-sm prose prose-sm prose-teal max-w-none ${msg.streaming ? 'typing' : ''}`}>
            <ReactMarkdown>{msg.content}</ReactMarkdown>
          </div>
        )}
        {msg.error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-600">
            {msg.error}
          </div>
        )}
        {!msg.streaming && msg.content && (
          <div className="flex gap-2 pl-1 text-[11px] text-gray-400">
            <button onClick={copy} className="hover:text-gray-600">{copied ? '✓ 已复制' : '复制'}</button>
            {isLast && (
              <button onClick={() => useApp.getState().regenerate()}
                      className="hover:text-gray-600">重新生成</button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

const QUICK_ASKS = ['今天天气怎么样？', '今天穿什么？', '晚上吃什么？', '帮我安排下今天']

export default function ChatView() {
  const { messages, generating, send, stop, conversationId } = useApp()
  const [input, setInput] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const submit = () => {
    const text = input.trim()
    if (!text || generating) return
    setInput('')
    send(text)
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 overflow-y-auto px-4 py-6">
        <div className="mx-auto flex max-w-3xl flex-col gap-4">
          {messages.length === 0 && (
            <div className="mt-16 text-center">
              <div className="text-2xl font-semibold text-gray-800">你好，我是你的生活助手</div>
              <div className="mt-2 text-sm text-gray-500">
                我知道你所在的城市、今天的天气和你的日程，给出具体可执行的建议
              </div>
              <div className="mt-6 flex flex-wrap justify-center gap-2">
                {QUICK_ASKS.map((q) => (
                  <button key={q} onClick={() => send(q)}
                          className="rounded-full border border-gray-200 bg-white px-4 py-2 text-sm text-gray-600 shadow-sm transition hover:border-teal-600 hover:text-teal-700">
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <MessageBubble key={m.id} msg={m} isLast={i === messages.length - 1 && m.role === 'assistant'} />
          ))}
          <div ref={bottomRef} />
        </div>
      </div>

      <div className="border-t border-gray-200 bg-white px-4 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className="mx-auto flex max-w-3xl items-end gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() }
            }}
            rows={1}
            placeholder={conversationId ? '继续对话…' : '问点什么，比如"今天穿什么"'}
            className="max-h-40 flex-1 resize-none rounded-xl border border-gray-200 px-4 py-2.5 text-sm outline-none focus:border-teal-600"
          />
          {generating ? (
            <button onClick={stop}
                    className="rounded-xl bg-gray-200 px-4 py-2.5 text-sm font-medium text-gray-700 hover:bg-gray-300">
              停止
            </button>
          ) : (
            <button onClick={submit} disabled={!input.trim()}
                    className="rounded-xl bg-teal-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-teal-700 disabled:opacity-40">
              发送
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
