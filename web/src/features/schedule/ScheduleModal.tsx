import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { useApp } from '../../stores/app'

const impLabel: Record<number, string> = { 1: '低', 2: '中', 3: '高' }

export default function ScheduleModal() {
  const { scheduleOpen, setScheduleOpen, refreshContext } = useApp()
  const [scope, setScope] = useState<'today' | 'week'>('today')
  const [events, setEvents] = useState<any[]>([])
  const [tab, setTab] = useState<'list' | 'add' | 'import'>('list')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  // 手动新增表单
  const [title, setTitle] = useState('')
  const [startsAt, setStartsAt] = useState('')
  const [location, setLocation] = useState('')
  const [importance, setImportance] = useState(2)
  // 导入
  const [paste, setPaste] = useState('')

  const reload = () => {
    api.schedule(scope).then((d) => setEvents(d.events ?? [])).catch(() => setEvents([]))
  }
  useEffect(() => { if (scheduleOpen) reload() }, [scheduleOpen, scope])

  if (!scheduleOpen) return null

  const act = async (fn: () => Promise<any>, ok: string) => {
    setBusy(true); setMsg('')
    try { await fn(); setMsg(ok); reload(); refreshContext() }
    catch (e: any) { setMsg(`❌ ${e.message}`) }
    finally { setBusy(false) }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={() => setScheduleOpen(false)}>
      <div className="max-h-[85vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">📅 日程管理</h2>
          <div className="flex items-center gap-1">
            <a href="/api/schedule/export.ics" download="life-agent.ics"
               title="导出为日历文件（可导入手机日历）"
               className="rounded-lg px-2 py-1 text-xs text-gray-500 hover:bg-gray-100">导出日历</a>
            <button onClick={() => setScheduleOpen(false)} className="rounded-lg px-2 py-1 text-gray-400 hover:bg-gray-100">✕</button>
          </div>
        </div>

        <div className="mt-3 flex gap-2">
          {(['list', 'add', 'import'] as const).map((t) => (
            <button key={t} onClick={() => setTab(t)}
              className={`rounded-lg px-3 py-1.5 text-sm ${tab === t ? 'bg-indigo-600 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'}`}>
              {t === 'list' ? '列表' : t === 'add' ? '手动新增' : '导入'}
            </button>
          ))}
          {tab === 'list' && (
            <div className="ml-auto flex gap-1 text-xs">
              {(['today', 'week'] as const).map((s) => (
                <button key={s} onClick={() => setScope(s)}
                  className={`rounded-md px-2 py-1 ${scope === s ? 'bg-gray-800 text-white' : 'bg-gray-100 text-gray-500'}`}>
                  {s === 'today' ? '今天' : '本周'}
                </button>
              ))}
            </div>
          )}
        </div>

        {msg && <div className="mt-2 rounded-lg bg-gray-50 px-3 py-2 text-xs text-gray-600">{msg}</div>}

        {tab === 'list' && (
          <div className="mt-3 divide-y divide-gray-100">
            {events.length === 0 && <div className="py-6 text-center text-sm text-gray-400">暂无日程</div>}
            {events.map((e) => (
              <div key={e.id} className="flex items-center gap-3 py-2.5">
                <div className="w-24 shrink-0 text-xs text-gray-500">
                  {e.starts_at?.slice(5, 16).replace('T', ' ')}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm text-gray-800">
                    {e.title}
                    {e.importance >= 3 && <span className="ml-1 text-[10px] text-red-500">重要</span>}
                  </div>
                  {e.location && <div className="truncate text-xs text-gray-400">@ {e.location} · {impLabel[e.importance]}</div>}
                </div>
                <span className="rounded bg-gray-100 px-1.5 py-0.5 text-[10px] text-gray-400">{e.source}</span>
                <button onClick={() => act(() => api.deleteEvent(e.id), '已删除')}
                  className="rounded-lg px-2 py-1 text-xs text-gray-400 hover:bg-red-50 hover:text-red-500">删除</button>
              </div>
            ))}
          </div>
        )}

        {tab === 'add' && (
          <div className="mt-3 space-y-2.5">
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="标题，如：和客户开会"
              className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none" />
            <div className="flex gap-2">
              <input type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)}
                className="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none" />
              <select value={importance} onChange={(e) => setImportance(Number(e.target.value))}
                className="rounded-lg border border-gray-200 px-2 py-2 text-sm">
                {[1, 2, 3].map((v) => <option key={v} value={v}>重要度 {impLabel[v]}</option>)}
              </select>
            </div>
            <input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="地点（选填，填了会给出发建议）"
              className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none" />
            <button disabled={busy || !title || !startsAt}
              onClick={async () => {
                const r: any = await api.addEvent({ title, starts_at: startsAt, location: location || null, importance })
                if (r.conflicts?.length) {
                  const names = r.conflicts.map((c: any) => `「${c.title}」${c.starts_at.slice(11, 16)}-${c.ends_at.slice(11, 16)}`).join('、')
                  const keep = window.confirm(`⚠️ 与已有日程时间冲突：${names}\n\n仍要保留这条日程吗？`)
                  if (!keep) { await api.deleteEvent(r.event.id); setMsg('已取消（检测到时间冲突）'); return }
                }
                act(() => Promise.resolve(r), '已添加')
              }}
              className="w-full rounded-lg bg-indigo-600 py-2 text-sm text-white hover:bg-indigo-700 disabled:opacity-40">
              添加日程
            </button>
          </div>
        )}

        {tab === 'import' && (
          <div className="mt-3 space-y-3">
            <div>
              <div className="text-xs text-gray-500">① 粘贴文本（每行一条，如「14:00-15:30 和客户开会 在会议室A」）</div>
              <textarea value={paste} onChange={(e) => setPaste(e.target.value)} rows={4}
                className="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none" />
              <button disabled={busy || !paste.trim()}
                onClick={() => act(() => api.importText(paste).then((r) => setMsg(`导入 ${r.imported} 条${r.skipped.length ? `，跳过 ${r.skipped.length} 条` : ''}`)), '')}
                className="mt-1 w-full rounded-lg bg-indigo-600 py-2 text-sm text-white hover:bg-indigo-700 disabled:opacity-40">
                导入粘贴文本
              </button>
            </div>
            <div>
              <div className="text-xs text-gray-500">② 上传文件（.ics 日历 / .csv 表格，UTF-8 或 GBK）</div>
              <input type="file" accept=".ics,.csv,.txt"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) act(() => api.importFile(f).then((r) => setMsg(`导入 ${r.imported} 条${r.skipped.length ? `，跳过 ${r.skipped.length} 条` : ''}`)), '')
                  e.target.value = ''
                }}
                className="mt-1 w-full text-sm" />
            </div>
            <div className="text-[11px] leading-5 text-gray-400">
              解析失败的行不会入库，会在消息里说明原因。导入后在对话里说「帮我安排下今天」即可看到时间轴与出发建议。
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
