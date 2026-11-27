// 三段式布局：左侧栏（<768px 抽屉化）/ 中间消息流 / 右侧上下文面板（<1024px 折叠）
import { useEffect, useState } from 'react'
import { useApp } from './stores/app'
import Sidebar from './components/layout/Sidebar'
import ContextPanel from './components/layout/ContextPanel'
import ChatView from './components/chat/ChatView'
import SettingsModal from './features/settings/SettingsModal'
import ProfileModal from './features/profile/ProfileModal'
import ScheduleModal from './features/schedule/ScheduleModal'
import Onboarding from './features/onboarding/Onboarding'
import AuthModal from './features/auth/AuthModal'
import { api, getToken, clearToken } from './api/client'
import ErrorBoundary from './components/ErrorBoundary'

export default function App() {
  const { refreshConversations, refreshContext, refreshFeatureStatus } = useApp()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [showContext, setShowContext] = useState(true)
  const [authNeeded, setAuthNeeded] = useState(false)
  const [authChecked, setAuthChecked] = useState(false)
  const [username, setUsername] = useState('')

  // 启动：multi_user 模式且无令牌 → 弹登录；有令牌先验证（拉 context，401 时 auth:required 会再触发）
  useEffect(() => {
    api.authMode().then(({ mode }) => {
      if (mode === 'multi_user') {
        if (!getToken()) { setAuthNeeded(true); setAuthChecked(true); return }
        fetch('/api/context', { headers: { Authorization: `Bearer ${getToken()}` } })
          .then((r) => {
            if (r.status === 401) { clearToken(); setAuthNeeded(true) }
          })
          .finally(() => setAuthChecked(true))
      } else {
        setAuthChecked(true)
      }
    }).catch(() => setAuthChecked(true))
    const onAuthRequired = () => setAuthNeeded(true)
    window.addEventListener('auth:required', onAuthRequired)
    return () => window.removeEventListener('auth:required', onAuthRequired)
  }, [])

  // 登录完成后刷新数据
  useEffect(() => {
    if (!authNeeded && authChecked) {
      refreshConversations(); refreshContext(); refreshFeatureStatus()
    }
  }, [authNeeded, authChecked])

  useEffect(() => {
    refreshConversations()
    refreshContext()
    refreshFeatureStatus()
    const mq = window.matchMedia('(min-width: 1024px)')
    setShowContext(mq.matches)
    const fn = (e: MediaQueryListEvent) => setShowContext(e.matches)
    mq.addEventListener('change', fn)
    return () => mq.removeEventListener('change', fn)
  }, [])

  return (
    <ErrorBoundary>
    <div className="flex h-full">
      {/* 桌面左侧栏 */}
      <div className="hidden md:block">
        <Sidebar />
      </div>
      {/* 窄屏抽屉 */}
      {drawerOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden" onClick={() => setDrawerOpen(false)}>
          <div className="h-full" onClick={(e) => e.stopPropagation()}><Sidebar onNavigate={() => setDrawerOpen(false)} /></div>
          <div className="flex-1 bg-black/40" />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-3 border-b border-gray-200 bg-white px-4 py-2.5 md:hidden">
          <button onClick={() => setDrawerOpen(true)} className="text-gray-500">☰</button>
          <span className="font-semibold">Life Agent</span>
          <button onClick={() => setShowContext((v) => !v)} className="ml-auto text-sm text-teal-600">
            {showContext ? '隐藏面板' : '今日面板'}
          </button>
        </div>
        <Onboarding />
        <div className="min-h-0 flex-1">
          <ChatView />
        </div>
      </div>

      {showContext && (
        <div className="hidden lg:block">
          <ContextPanel />
        </div>
      )}
      {showContext && (
        <div className="lg:hidden">
          <ContextPanel />
        </div>
      )}

      <SettingsModal />
      <ProfileModal />
      <AuthModal open={authNeeded} onDone={() => { setAuthNeeded(false); window.location.reload() }} />
      <ScheduleModal />
    </div>
    </ErrorBoundary>
  )
}
