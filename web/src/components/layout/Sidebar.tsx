// 左侧栏：新建对话 / 历史会话 / 设置入口
import { useApp } from '../../stores/app'

export default function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { conversations, conversationId, newConversation, loadConversation,
          deleteConversation, setSettingsOpen, setProfileOpen, setScheduleOpen } = useApp()
  return (
    <div className="flex h-full w-60 flex-col bg-gray-900 text-gray-200">
      <div className="px-4 pt-5 pb-3 text-lg font-semibold text-white">Life Agent</div>
      <button
        onClick={() => { newConversation(); onNavigate?.() }}
        className="mx-3 mb-3 rounded-lg bg-teal-600 px-3 py-2 text-sm font-medium text-white hover:bg-teal-700">
        ＋ 新建对话
      </button>

      <div className="px-4 pb-1 text-xs uppercase tracking-wider text-gray-500">历史会话</div>
      <div className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
        {conversations.length === 0 && (
          <div className="px-2 py-4 text-xs text-gray-600">还没有对话</div>
        )}
        {conversations.map((c) => (
          <div key={c.id}
               className={`group flex items-center rounded-lg px-2 py-2 text-sm ${
                 c.id === conversationId ? 'bg-gray-700 text-white' : 'hover:bg-gray-800'}`}>
            <button className="flex-1 truncate text-left"
                    onClick={() => { loadConversation(c.id); onNavigate?.() }}
                    title={c.title}>
              {c.title}
            </button>
            <button
              onClick={async () => {
                await deleteConversation(c.id)
              }}
              className="ml-1 hidden text-gray-500 hover:text-red-400 group-hover:block"
              title="删除">✕</button>
          </div>
        ))}
      </div>

      <button
        onClick={() => { setScheduleOpen(true); onNavigate?.() }}
        className="mx-3 mb-2 rounded-lg border border-gray-700 px-3 py-2 text-left text-sm hover:bg-gray-800">
        📅 日程（导入 / 时间轴）
      </button>
      <button
        onClick={() => { setProfileOpen(true); onNavigate?.() }}
        className="mx-3 mb-2 rounded-lg border border-gray-700 px-3 py-2 text-left text-sm hover:bg-gray-800">
        👤 个人档案
      </button>
      <button
        onClick={() => { setSettingsOpen(true); onNavigate?.() }}
        className="m-3 rounded-lg border border-gray-700 px-3 py-2 text-left text-sm hover:bg-gray-800">
        ⚙ 设置（模型与密钥 / 城市）
      </button>
    </div>
  )
}
