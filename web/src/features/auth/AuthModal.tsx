// 登录/注册弹窗：multi_user 模式下的入口；邀请码注册
import { useState } from 'react'
import { api, setToken } from '../../api/client'

export default function AuthModal({ open, onDone }:
  { open: boolean; onDone: () => void }) {
  const [tab, setTab] = useState<'login' | 'register'>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [invite, setInvite] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  if (!open) return null

  const submit = async () => {
    setErr(''); setBusy(true)
    try {
      const r = tab === 'login'
        ? await api.login({ username, password })
        : await api.register({ username, password, invite })
      setToken(r.token)
      onDone()
    } catch (e: any) {
      setErr(String(e.message || e).replace(/^\d+\s*/, ''))
    } finally {
      setBusy(false)
    }
  }

  const inputCls = 'w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none'
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50"
         onClick={(e) => e.stopPropagation()}>
      <div className="w-[360px] rounded-2xl bg-white p-6 shadow-xl">
        <h2 className="text-lg font-semibold">Life Agent</h2>
        <div className="mt-3 flex gap-2">
          {(['login', 'register'] as const).map((t) => (
            <button key={t} onClick={() => { setTab(t); setErr('') }}
              className={`flex-1 rounded-lg py-1.5 text-sm ${tab === t ? 'bg-indigo-600 text-white' : 'bg-gray-100 text-gray-600'}`}>
              {t === 'login' ? '登录' : '注册'}
            </button>
          ))}
        </div>

        <div className="mt-4 space-y-3">
          <input value={username} onChange={(e) => setUsername(e.target.value)}
            placeholder="用户名（2-24 位）" className={inputCls} />
          <input value={password} onChange={(e) => setPassword(e.target.value)}
            type="password" placeholder="密码（至少 6 位）" className={inputCls}
            onKeyDown={(e) => e.key === 'Enter' && submit()} />
          {tab === 'register' && (
            <input value={invite} onChange={(e) => setInvite(e.target.value)}
              placeholder="邀请码（向管理员获取）" className={inputCls} />
          )}
          {err && <div className="text-xs text-red-500">{err}</div>}
          <button disabled={busy || !username || !password}
            onClick={submit}
            className="w-full rounded-lg bg-indigo-600 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-40">
            {busy ? '处理中…' : tab === 'login' ? '登录' : '注册并登录'}
          </button>
          <div className="text-[11px] leading-4 text-gray-400">
            数据按账号完全隔离；对话内容仅发送给你自己配置的模型服务商。
          </div>
        </div>
      </div>
    </div>
  )
}
