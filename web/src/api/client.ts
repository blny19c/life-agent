// REST 客户端（生产模式同源 /api；开发模式走 vite proxy）
const BASE = ''

const TOKEN_KEY = 'life_agent_token'
export const getToken = () => localStorage.getItem(TOKEN_KEY) || ''
export const setToken = (t: string) => localStorage.setItem(TOKEN_KEY, t)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)
export const getUsername = () => {
  try {
    const payload = atob(getToken().split('|')[0] || getToken())
    return payload.split('|')[0] || ''
  } catch { return '' }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  const r = await fetch(BASE + path, { headers, ...init })
  if (r.status === 401 && !path.startsWith('/api/auth/')) {
    // 登录态失效：清令牌并通知 UI 弹登录框
    clearToken()
    window.dispatchEvent(new CustomEvent('auth:required'))
  }
  if (!r.ok) {
    const text = await r.text().catch(() => '')
    let detail = text
    try { detail = JSON.parse(text).detail || text } catch { /* keep raw */ }
    throw new Error(`${r.status} ${detail.slice(0, 200)}`)
  }
  return r.json()
}

export const api = {
  getUsername: () => localStorage.getItem('life_agent_username') || '',
  logout: () => { clearToken(); localStorage.removeItem('life_agent_username') },
  authMode: () => req<{ mode: string }>('/api/auth/mode'),
  register: (body: { username: string; password: string; invite: string }) =>
    req<{ ok: boolean; token: string; user_id: string }>('/api/auth/register', { method: 'POST', body: JSON.stringify(body) }).then((r) => {
      localStorage.setItem('life_agent_username', r.user_id)
      return r
    }),
  login: (body: { username: string; password: string }) =>
    req<{ ok: boolean; token: string; user_id: string }>('/api/auth/login', { method: 'POST', body: JSON.stringify(body) }).then((r) => {
      localStorage.setItem('life_agent_username', r.user_id)
      return r
    }),
  // 上下文
  context: () => req<any>('/api/context'),
  featureStatus: () => req<any>('/api/settings/feature-status'),
  settings: () => req<any>('/api/settings'),
  saveSettings: (body: { city?: string; theme?: string }) =>
    req<any>('/api/settings', { method: 'POST', body: JSON.stringify(body) }),

  // 会话
  conversations: () => req<any[]>('/api/conversations'),
  conversation: (id: number) => req<any>(`/api/conversations/${id}`),
  deleteConversation: (id: number) =>
    req<any>(`/api/conversations/${id}`, { method: 'DELETE' }),

  // 模型配置
  models: () => req<any[]>('/api/settings/models'),
  saveModel: (body: any) =>
    req<any>('/api/settings/models', { method: 'POST', body: JSON.stringify(body) }),
  deleteModel: (id: number) =>
    req<any>(`/api/settings/models/${id}`, { method: 'DELETE' }),
  activateModel: (id: number) =>
    req<{ ok: boolean }>(`/api/settings/models/${id}/activate`, { method: 'POST' }),
  sendFeedback: (body: { card_type: string; ref_name: string; verdict: 'up' | 'down' }) =>
    req<{ ok: boolean }>('/api/settings/feedback', { method: 'POST', body: JSON.stringify(body) }),
  locateByCoords: (lat: number, lng: number) =>
    req<{ ok: boolean; city: string; district: string; location_text: string }>(
      '/api/profile/location', { method: 'POST', body: JSON.stringify({ lat, lng }) }),
  locateByIp: () =>
    req<{ ok: boolean; city: string; location_text: string }>('/api/profile/ip-locate', { method: 'POST' }),
  feedbackList: () => req<{ feedback: { card_type: string; ref_name: string; verdict: string; created_at: string }[] }>('/api/settings/feedback'),
  feedbackCancel: (card_type: string, ref_name: string) =>
    req<{ ok: boolean; removed: number }>(
      `/api/settings/feedback?card_type=${encodeURIComponent(card_type)}&ref_name=${encodeURIComponent(ref_name)}`,
      { method: 'DELETE' }),
  clearFeedback: (card_type: string, ref_name: string) =>
    req<{ ok: boolean; removed: number }>(
      `/api/settings/feedback?card_type=${encodeURIComponent(card_type)}&ref_name=${encodeURIComponent(ref_name)}`,
      { method: 'DELETE' }),
  listMemory: () => req<{ notes: { id: number; kind: string; content: string; created_at: string }[] }>('/api/settings/memory'),
  deleteMemory: (id: number) =>
    req<{ ok: boolean }>(`/api/settings/memory/${id}`, { method: 'DELETE' }),
  testModel: (id: number) =>
    req<any>(`/api/settings/models/${id}/test`, { method: 'POST' }),

  // 个人档案
  profile: () => req<{ structured: Record<string, any>; free_text: string }>('/api/profile'),
  profileFields: () => req<any[]>('/api/profile/fields'),
  saveProfile: (body: { structured?: Record<string, any>; free_text?: string }) =>
    req<any>('/api/profile', { method: 'PUT', body: JSON.stringify(body) }),
  clearProfile: () => req<any>('/api/profile', { method: 'DELETE' }),

  // 日程
  schedule: (scope: 'today' | 'week' = 'today') =>
    req<{ events: any[] }>(`/api/schedule?scope=${scope}`),
  addEvent: (body: { title: string; starts_at: string; ends_at?: string | null;
                     location?: string | null; importance?: number }) =>
    req<any>('/api/schedule', { method: 'POST', body: JSON.stringify(body) }),
  deleteEvent: (id: number) => req<any>(`/api/schedule/${id}`, { method: 'DELETE' }),
  importText: (text: string) =>
    req<{ imported: number; skipped: string[] }>('/api/schedule/import/text',
      { method: 'POST', body: JSON.stringify({ text }) }),
  importFile: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    const headers: Record<string, string> = {}
    const token = getToken()
    if (token) headers['Authorization'] = `Bearer ${token}`
    return fetch('/api/schedule/import/file', { method: 'POST', body: fd, headers })
      .then(async (r) => {
        if (!r.ok) throw new Error(`${r.status} ${(await r.text()).slice(0, 200)}`)
        return r.json() as Promise<{ imported: number; skipped: string[] }>
      })
  },
}

// SSE：POST + ReadableStream 逐块解析 `data: {...}`
export interface SseHandlers {
  onEvent: (ev: any) => void
  signal?: AbortSignal
}

export async function streamChat(body: { conversation_id?: number | null; content: string },
                                 h: SseHandlers) {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  const r = await fetch(`${BASE}/api/chat`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
    signal: h.signal,
  })
  if (!r.ok || !r.body) throw new Error(`连接失败（HTTP ${r.status}）`)
  const reader = r.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    let idx: number
    while ((idx = buf.indexOf('\n\n')) >= 0) {
      const frame = buf.slice(0, idx)
      buf = buf.slice(idx + 2)
      for (const line of frame.split('\n')) {
        if (line.startsWith('data:')) {
          try { h.onEvent(JSON.parse(line.slice(5).trim())) } catch { /* 跳过坏帧 */ }
        }
      }
    }
  }
}
