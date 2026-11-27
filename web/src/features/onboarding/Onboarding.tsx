// 首次使用引导提示（未配密钥时主界面顶部的引导条，不阻塞进入主界面）
import { useApp } from '../../stores/app'

export default function Onboarding() {
  const { featureStatus, setSettingsOpen } = useApp()
  if (!featureStatus || featureStatus.chat_enabled) return null
  return (
    <div className="flex items-center justify-between border-b border-amber-200 bg-amber-50 px-6 py-2.5 text-sm text-amber-800">
      <span>三步开始：① 选城市（右侧面板）→ ② 填基础档案（第 2 批开放）→ ③ 配一个模型密钥。当前缺第 ③ 步。</span>
      <button onClick={() => setSettingsOpen(true)}
              className="ml-4 whitespace-nowrap rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-700">
        去配置密钥
      </button>
    </div>
  )
}
