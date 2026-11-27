// 错误边界：渲染期运行时报错时显示可读信息，而不是白屏
import { Component, type ReactNode } from 'react'

interface Props { children: ReactNode }
interface State { error: Error | null }

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: unknown) {
    console.error('Life Agent 渲染异常：', error, info)
  }

  render() {
    if (this.state.error) {
      return (
        <div className="flex h-full items-center justify-center p-6">
          <div className="max-w-md rounded-2xl border border-red-200 bg-red-50 p-5 text-sm text-red-700">
            <div className="text-base font-semibold">界面渲染出错了</div>
            <div className="mt-2 break-all rounded bg-white p-2 font-mono text-xs">
              {this.state.error.message}
            </div>
            <div className="mt-3">试试：强刷新（Ctrl+F5）→ 仍不行则点下方按钮清空前端状态。</div>
            <button
              onClick={() => { localStorage.clear(); sessionStorage.clear(); location.reload() }}
              className="mt-3 rounded-lg bg-red-600 px-4 py-2 text-white hover:bg-red-700">
              清空前端缓存并刷新
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
