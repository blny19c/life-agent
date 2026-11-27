// 个人档案编辑弹窗：结构化字段（由 /api/profile/fields 驱动）+ 自由文本 + 导出/清空
import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { useApp } from '../../stores/app'

export default function ProfileModal() {
  const { profileOpen, setProfileOpen, refreshContext } = useApp()
  const [fields, setFields] = useState<any[]>([])
  const [structured, setStructured] = useState<Record<string, any>>({})
  const [freeText, setFreeText] = useState('')
  const [saved, setSaved] = useState(false)
  const [feedback, setFeedback] = useState<{ card_type: string; ref_name: string; verdict: string; created_at: string }[]>([])

  useEffect(() => {
    if (!profileOpen) return
    Promise.all([api.profileFields(), api.profile(), api.feedbackList()]).then(([f, p, fb]) => {
      setFields(f)
      setStructured(p.structured || {})
      setFreeText(p.free_text || '')
      setFeedback(fb.feedback || [])
    })
  }, [profileOpen])

  if (!profileOpen) return null

  const save = async () => {
    await api.saveProfile({ structured, free_text: freeText })
    setSaved(true)
    setTimeout(() => setSaved(false), 1500)
    await refreshContext()
  }

  const set = (key: string, val: any) =>
    setStructured((s) => ({ ...s, [key]: val }))

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40"
         onClick={() => setProfileOpen(false)}>
      <div className="max-h-[85vh] w-[560px] overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"
           onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">个人档案</h2>
          <div className="flex items-center gap-3">
            <a href="/api/profile/export" download
               className="text-xs text-teal-600 hover:underline">导出 JSON</a>
            <button
              onClick={async () => {
                if (confirm('确定清空全部档案数据？此操作不可恢复。')) {
                  await api.clearProfile()
                  setStructured({}); setFreeText('')
                  await refreshContext()
                }
              }}
              className="text-xs text-red-500 hover:underline">清空档案</button>
            <button className="text-gray-400 hover:text-gray-600" onClick={() => setProfileOpen(false)}>✕</button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          {fields.map((f) => (
            <label key={f.key} className="block text-xs text-gray-600">
              {f.label}
              {f.type === 'select' ? (
                <select value={structured[f.key] ?? ''} onChange={(e) => set(f.key, e.target.value)}
                        className="mt-1 w-full rounded-lg border border-gray-200 px-2.5 py-2 text-sm outline-none focus:border-teal-600">
                  {f.options.map((o: string) => <option key={o} value={o}>{o || '（未设置）'}</option>)}
                </select>
              ) : (
                <input type={f.type} value={structured[f.key] ?? ''} placeholder={f.placeholder}
                       onChange={(e) => set(f.key, f.type === 'number' ? Number(e.target.value) || '' : e.target.value)}
                       className="mt-1 w-full rounded-lg border border-gray-200 px-2.5 py-2 text-sm outline-none focus:border-teal-600" />
              )}
            </label>
          ))}
        </div>

        <label className="mt-4 block text-xs text-gray-600">
          补充说明（自由文本，AI 会参考）
          <textarea value={freeText} rows={3}
                    onChange={(e) => setFreeText(e.target.value)}
                    placeholder="如：上装偏好深色；周末常爬山；对羊毛过敏…"
                    className="mt-1 w-full resize-none rounded-lg border border-gray-200 px-2.5 py-2 text-sm outline-none focus:border-teal-600" />
        </label>

        <div className="mt-2 text-[11px] text-gray-400">
          隐私：档案仅存本机数据库；对话中也可直接说"我不吃辣了"，AI 会更新档案并让你确认。
        </div>

        {/* 已评价的店铺/景点（B4 反馈记录，可自行取消） */}
        <section className="mt-6">
          <h3 className="mb-2 text-sm font-semibold text-gray-700">
            我的评价记录
            <span className="ml-2 text-xs font-normal text-gray-400">
              👎 过的店不再推荐；取消后重新进入推荐池
            </span>
          </h3>
          {feedback.length === 0 ? (
            <div className="rounded-lg border border-dashed border-gray-200 p-3 text-xs text-gray-400">
              暂无评价。在餐厅/商场/景点卡片上点 👍 或 👎 即可记录。
            </div>
          ) : (
            <div className="space-y-1.5">
              {feedback.map((fb, i) => (
                <div key={i} className="flex items-center gap-2 rounded-lg border border-gray-100 p-2">
                  <span className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] ${
                    fb.verdict === 'up' ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-600'}`}>
                    {fb.verdict === 'up' ? '👍 喜欢' : '👎 不合适'}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-xs text-gray-700">{fb.ref_name}</span>
                  <span className="shrink-0 text-[10px] text-gray-300">{fb.created_at}</span>
                  <button
                    onClick={async () => {
                      await api.feedbackCancel(fb.card_type, fb.ref_name)
                      setFeedback((fs) => fs.filter((x) => !(x.card_type === fb.card_type && x.ref_name === fb.ref_name)))
                    }}
                    className="shrink-0 text-[10px] text-gray-300 hover:text-red-500">取消评价</button>
                </div>
              ))}
            </div>
          )}
        </section>

        <div className="mt-4 flex justify-end items-center gap-3">
          {saved && <span className="text-xs text-teal-600">已保存 ✓</span>}
          <button onClick={save}
                  className="rounded-lg bg-teal-600 px-5 py-2 text-sm font-medium text-white hover:bg-teal-700">
            保存
          </button>
        </div>
      </div>
    </div>
  )
}
