// 设置弹窗：模型与密钥（BYOK，后四位回显 + 连通性测试）、城市
import { useEffect, useState } from 'react'
import { api, getToken, clearToken } from '../../api/client'
import HelpModal from '../help/HelpModal'
import { useApp } from '../../stores/app'

const PRESETS: { name: string; provider: string; base_url: string; model: string }[] = [
  { name: 'DeepSeek', provider: 'openai_compatible', base_url: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
  { name: 'Kimi', provider: 'openai_compatible', base_url: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k' },
  { name: '通义千问', provider: 'openai_compatible', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
  { name: '硅基流动', provider: 'openai_compatible', base_url: 'https://api.siliconflow.cn/v1', model: 'Qwen/Qwen2.5-7B-Instruct' },
  { name: 'Ollama 本地', provider: 'openai_compatible', base_url: 'http://127.0.0.1:11434/v1', model: 'qwen2.5:7b' },
  { name: 'Claude', provider: 'anthropic', base_url: 'https://api.anthropic.com', model: 'claude-sonnet-4-5' },
  { name: 'Gemini', provider: 'gemini', base_url: 'https://generativelanguage.googleapis.com', model: 'gemini-2.5-flash' },
]
const PROVIDER_LABEL: Record<string, string> = {
  openai_compatible: 'OpenAI 兼容', anthropic: 'Anthropic', gemini: 'Gemini',
}

export default function SettingsModal() {
  const { settingsOpen, setSettingsOpen, refreshFeatureStatus, refreshContext, context } = useApp()
  const [models, setModels] = useState<any[]>([])
  const [city, setCity] = useState(context?.city || '')
  const [form, setForm] = useState({ provider: 'openai_compatible', base_url: '', api_key: '', model: '' })
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState<number | null>(null)
  const [authMode, setAuthMode] = useState('single_user')
  const [helpOpen, setHelpOpen] = useState(false)
  const [memories, setMemories] = useState<{ id: number; kind: string; content: string; created_at: string }[]>([])
  const removeMemory = async (id: number) => {
    await api.deleteMemory(id)
    setMemories((ms) => ms.filter((m) => m.id !== id))
  }
  const [testResult, setTestResult] = useState<Record<number, any>>({})

  const reload = async () => {
    setModels(await api.models())
  }

  useEffect(() => {
    if (settingsOpen) {
      reload()
      api.settings().then((s) => setCity(s.city))
      api.listMemory().then((r) => setMemories(r.notes ?? []))
      api.authMode().then((m) => setAuthMode(m.mode))
    }
  }, [settingsOpen])

  if (!settingsOpen) return null

  const save = async () => {
    if (!form.base_url || !form.api_key || !form.model) return
    setSaving(true)
    try {
      await api.saveModel({ ...form, role: 'primary' })
      setForm({ provider: 'openai_compatible', base_url: '', api_key: '', model: '' })
      await reload()
      await refreshFeatureStatus()
    } finally { setSaving(false) }
  }

  const test = async (id: number) => {
    setTesting(id)
    try {
      const result = await api.testModel(id)
      setTestResult((r) => ({ ...r, [id]: result }))
    } finally { setTesting(null) }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40"
         onClick={() => setSettingsOpen(false)}>
      <div className="max-h-[85vh] w-[560px] overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"
           onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">设置</h2>
          <button className="text-gray-400 hover:text-gray-600" onClick={() => setSettingsOpen(false)}>✕</button>
        </div>

        {/* 账号（multi_user 模式） */}
        {authMode === 'multi_user' && (
          <section className="mb-6">
            <h3 className="mb-2 text-sm font-semibold text-gray-700">账号</h3>
            <div className="flex items-center justify-between rounded-lg border border-gray-100 p-3">
              <span className="text-sm text-gray-700">
                当前用户：<b>{api.getUsername()}</b>
                <span className="ml-2 text-[10px] text-gray-400">数据与本账号绑定，他人不可见</span>
              </span>
              <button onClick={() => { api.logout(); window.location.reload() }}
                      className="rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-600 hover:bg-gray-50">
                退出登录
              </button>
            </div>
          </section>
        )}

        {/* 长期记忆（A3） */}
        <section className="mb-6">
          <h3 className="mb-2 text-sm font-semibold text-gray-700">
            长期记忆
            <span className="ml-2 text-xs font-normal text-gray-400">
              对话自动沉淀的偏好与经历，引用时更懂你；可随时删除
            </span>
          </h3>
          {memories.length === 0 ? (
            <div className="rounded-lg border border-dashed border-gray-200 p-3 text-xs text-gray-400">
              暂无沉淀。多聊几轮后，系统会用轻任务模型自动提炼你的偏好与经历。
            </div>
          ) : (
            <div className="space-y-1.5">
              {memories.map((m) => (
                <div key={m.id} className="flex items-start gap-2 rounded-lg border border-gray-100 p-2">
                  <span className="shrink-0 rounded bg-teal-50 px-1.5 py-0.5 text-[10px] text-teal-700">
                    {{ preference: '偏好', experience: '经历', commitment: '约定' }[m.kind] ?? m.kind}
                  </span>
                  <span className="min-w-0 flex-1 text-xs text-gray-700">{m.content}</span>
                  <button onClick={() => removeMemory(m.id)}
                          className="shrink-0 text-[10px] text-gray-300 hover:text-red-500">删除</button>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* 模型与密钥 */}
        <section className="mb-6">
          <h3 className="mb-2 text-sm font-semibold text-gray-700">模型与密钥（自备，本地加密存储）</h3>
          <div className="mb-3 space-y-2">
            {models.length === 0 && (
              <div className="rounded-lg bg-amber-50 p-3 text-xs text-amber-700">
                尚未配置模型——对话能力未启用。填写下方表单即可开通。
              </div>
            )}
            {models.map((m) => (
              <div key={m.id} className="flex items-center justify-between rounded-lg border border-gray-200 px-3 py-2 text-xs">
                <div>
                  <div className="font-medium">{m.model} <span className="ml-1 rounded bg-gray-100 px-1.5 py-0.5 text-gray-500">{PROVIDER_LABEL[m.provider] || m.provider}</span>
                  <span className={`ml-1 rounded px-1.5 py-0.5 ${m.is_active ? 'bg-teal-50 text-teal-700' : 'bg-gray-100 text-gray-400'}`}>{m.is_active ? '已启用' : '已停用'}</span></div>
                  <div className="text-gray-400">{m.base_url} · 密钥 {m.api_key_masked}</div>
                  {testResult[m.id] && (
                    <div className={testResult[m.id].ok ? 'text-teal-600' : 'text-red-500'}>
                      {testResult[m.id].ok
                        ? `✓ 连通正常，延迟 ${testResult[m.id].latency_ms}ms，回复：${testResult[m.id].reply}`
                        : `✗ ${testResult[m.id].error}`}
                    </div>
                  )}
                </div>
                <div className="flex gap-2">
                  {!m.is_active && (
                    <button onClick={async () => { await api.activateModel(m.id); await reload(); await refreshFeatureStatus() }}
                            className="rounded border border-teal-300 px-2 py-1 text-teal-700 hover:bg-teal-50">
                      设为主模型
                    </button>
                  )}
                  <button onClick={() => test(m.id)} disabled={testing === m.id}
                          className="rounded border border-gray-200 px-2 py-1 hover:border-teal-600 hover:text-teal-700 disabled:opacity-40">
                    {testing === m.id ? '测试中…' : '连通测试'}
                  </button>
                  <button onClick={async () => { await api.deleteModel(m.id); await reload(); await refreshFeatureStatus() }}
                          className="rounded border border-gray-200 px-2 py-1 text-red-500 hover:border-red-400">删除</button>
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-xl border border-gray-200 p-3">
            <div className="mb-2 flex flex-wrap gap-1.5">
              {PRESETS.map((p) => (
                <button key={p.name}
                        onClick={() => setForm((f) => ({ ...f, provider: p.provider, base_url: p.base_url, model: p.model }))}
                        className="rounded-full bg-gray-100 px-2.5 py-1 text-xs text-gray-600 hover:bg-teal-50 hover:text-teal-700">
                  {p.name}
                </button>
              ))}
            </div>
            <input value={form.base_url} onChange={(e) => setForm((f) => ({ ...f, base_url: e.target.value }))}
                   placeholder={form.provider === 'openai_compatible' ? 'Base URL（如 https://api.deepseek.com/v1）' : 'Base URL（留空用官方地址）'}
                   className="mb-2 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-teal-600" />
            <input value={form.api_key} type="password" onChange={(e) => setForm((f) => ({ ...f, api_key: e.target.value }))}
                   placeholder="API Key（仅存本机，加密存储，不回显）"
                   className="mb-2 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-teal-600" />
            <div className="flex gap-2">
              <input value={form.model} onChange={(e) => setForm((f) => ({ ...f, model: e.target.value }))}
                     placeholder="模型名（如 deepseek-chat）"
                     className="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-teal-600" />
              <button onClick={save} disabled={saving || !form.base_url || !form.api_key || !form.model}
                      className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-medium text-white hover:bg-teal-700 disabled:opacity-40">
                {saving ? '保存中…' : '保存'}
              </button>
            </div>
          </div>
        </section>

        {/* 城市 */}
        <section className="mb-4">
          <h3 className="mb-2 text-sm font-semibold text-gray-700">所在城市（定位第一优先级）</h3>
          <div className="flex gap-2">
            <input value={city} onChange={(e) => setCity(e.target.value)}
                   className="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-teal-600" />
            <button onClick={async () => { await api.saveSettings({ city }); await refreshContext() }}
                    className="rounded-lg bg-gray-100 px-4 py-2 text-sm hover:bg-gray-200">保存城市</button>
          </div>
          <p className="mt-1.5 text-[11px] text-gray-400">
            局域网 http 访问下浏览器定位不可用，始终以此城市为准。
          </p>
        </section>

        <button onClick={() => setHelpOpen(true)}
          className="mb-6 flex w-full items-center justify-between rounded-xl border border-teal-200 bg-teal-50 px-4 py-3 text-sm font-medium text-teal-800 hover:bg-teal-100">
          <span>📖 使用说明书</span>
          <span className="text-xs font-normal text-teal-600">全部功能与用法 · 建议新用户先读</span>
        </button>
      </div>
      <HelpModal open={helpOpen} onClose={() => setHelpOpen(false)} />
    </div>
  )
}
